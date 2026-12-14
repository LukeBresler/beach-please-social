"""
Instagram publishing via the Graph API (system-user token, graph.facebook.com).

Two-step flow per Meta's docs:
  1. POST /{ig-user-id}/media          -> creation_id
  2. POST /{ig-user-id}/media_publish  -> published media id

Needs IG_USER_ID + IG_ACCESS_TOKEN (see SETUP.md).

Safety behaviour (deliberate):
  - DRY_RUN=1 never calls Meta's publish endpoints at all.
  - On GitHub Actions, missing secrets are an ERROR, not a silent dry run,
    so a misconfigured pipeline can never look like a green run.
  - The token is verified before every post, and every Graph API failure
    is raised with Meta's own error code + message (never the token).
"""

import os
import time
import requests

GRAPH_VERSION = "v21.0"
GRAPH_BASE = f"https://graph.facebook.com/{GRAPH_VERSION}"


class InstagramError(RuntimeError):
    pass


def is_configured() -> bool:
    return bool(os.environ.get("IG_USER_ID") and os.environ.get("IG_ACCESS_TOKEN"))


def dry_run_requested() -> bool:
    return os.environ.get("DRY_RUN", "").strip().lower() in ("1", "true", "yes")


def is_live() -> bool:
    """True only when a real post would actually be made."""
    return is_configured() and not dry_run_requested()


class InstagramNetworkError(InstagramError):
    """No usable answer from Meta (timeout, dropped connection, 5xx). The request
    may or may not have taken effect on Meta's side."""
    pass


def _request(method: str, url: str, what: str, timeout: int = 30, retries: int = 0, **kwargs) -> dict:
    """requests wrapper: raises InstagramError with Meta's message, never leaks the token.

    retries > 0 retries ONLY network errors and 5xx answers, waiting 10s, 20s, ...
    Only pass retries for calls that are harmless to repeat (container creation,
    status checks, reads). Never for media_publish: use publish_container instead."""
    for attempt in range(retries + 1):
        try:
            resp = requests.request(method, url, timeout=timeout, **kwargs)
        except requests.RequestException as e:
            resp, problem = None, f"network error ({type(e).__name__})"
        else:
            if resp.status_code < 500:
                break
            problem = f"HTTP {resp.status_code} from Meta"
        if attempt < retries:
            wait = 10 * (attempt + 1)
            print(f"::warning::{what}: {problem}; retrying in {wait}s (attempt {attempt + 2} of {retries + 1})")
            time.sleep(wait)
        elif resp is None:
            raise InstagramNetworkError(f"{what} failed: {problem}") from None
    if resp.ok:
        return resp.json()
    try:
        err = resp.json().get("error", {})
    except ValueError:
        err = {}
    msg = err.get("message") or resp.text[:300]
    error_class = InstagramNetworkError if resp.status_code >= 500 else InstagramError
    raise error_class(
        f"{what} failed: HTTP {resp.status_code}, Graph error code {err.get('code')}: {msg}"
    )


def verify_token() -> str:
    """Confirms the token can see the Instagram account. Returns the username."""
    data = _request(
        "get",
        f"{GRAPH_BASE}/{os.environ['IG_USER_ID']}",
        "Token check",
        params={"fields": "id,username", "access_token": os.environ["IG_ACCESS_TOKEN"]},
    )
    return data.get("username", "?")


def wait_for_image(image_url: str, tries: int = 12, delay: int = 5) -> None:
    """Meta fetches the image itself, so make sure the public URL is serving it first."""
    for _ in range(tries):
        try:
            r = requests.get(image_url, timeout=15, stream=True)
            ok = r.status_code == 200 and r.headers.get("content-type", "").startswith("image/")
            r.close()
            if ok:
                return
        except requests.RequestException:
            pass
        time.sleep(delay)
    raise InstagramError(f"Image is not publicly reachable yet: {image_url}")


def publish_image(image_url: str, caption: str) -> dict:
    ig_user_id = os.environ["IG_USER_ID"]
    token = os.environ["IG_ACCESS_TOKEN"]

    created = _request(
        "post",
        f"{GRAPH_BASE}/{ig_user_id}/media",
        "Create media container",
        timeout=90,
        retries=2,
        data={"image_url": image_url, "caption": caption, "access_token": token},
    )
    creation_id = created["id"]

    status = None
    for _ in range(12):
        s = _request(
            "get",
            f"{GRAPH_BASE}/{creation_id}",
            "Container status check",
            retries=2,
            params={"fields": "status_code", "access_token": token},
        )
        status = s.get("status_code")
        if status == "FINISHED":
            break
        if status in ("ERROR", "EXPIRED"):
            raise InstagramError(f"Media container ended in status {status}")
        time.sleep(3)
    else:
        raise InstagramError(f"Media container never finished processing (last status: {status})")

    return publish_container(creation_id, caption, "Publish")


def publish_container(creation_id: str, caption: str, what: str) -> dict:
    """media_publish, retried only when we can PROVE the first attempt did not post.

    A timeout here is ambiguous: Meta may have published anyway. So after a network
    failure we wait, then ask Meta two questions:
      1. the container's own status_code (PUBLISHED means it went out), and
      2. whether this exact caption is on the account.
    Either says posted -> report success, no second attempt. Container still
    FINISHED and caption absent -> retry once. Anything else, or a check that
    cannot run -> stop with an error rather than risk a double post."""
    ig_user_id = os.environ["IG_USER_ID"]
    token = os.environ["IG_ACCESS_TOKEN"]
    url = f"{GRAPH_BASE}/{ig_user_id}/media_publish"
    data = {"creation_id": creation_id, "access_token": token}
    try:
        return _request("post", url, what, timeout=60, data=data)
    except InstagramNetworkError as first:
        print(f"::warning::{first}; checking whether it posted anyway before retrying")
        time.sleep(20)
        try:
            status = _request("get", f"{GRAPH_BASE}/{creation_id}", f"{what} container check",
                              retries=2, params={"fields": "status_code", "access_token": token}
                              ).get("status_code")
            posted = status == "PUBLISHED" or already_posted(caption, strict=True)
        except InstagramError as e:
            raise InstagramError(
                f"{first}. Could not confirm whether it posted ({e}), so NOT retrying "
                "to avoid a double post. Check the account by hand."
            ) from None
        if posted:
            print(f"::warning::{what}: it DID post (container {status}); not retrying")
            return {"id": None, "note": "confirmed posted after a timed-out publish call"}
        if status != "FINISHED":
            raise InstagramError(f"{first}. Container is now {status}, so NOT retrying. Check the account by hand.")
        print(f"::warning::{what}: not posted and container still FINISHED; retrying once")
        return _request("post", url, f"{what} (retry)", timeout=60, data=data)


def already_posted(caption: str, hours: int = 36, strict: bool = False) -> bool:
    """True if this exact caption is already on the account from the last `hours`.
    Stops a delayed or repeated workflow run from posting the same thing twice.
    If the check itself fails we warn loudly and carry on (a broken check must
    not silently stop all posting) -- unless strict=True, where the error is
    raised, because the caller is deciding whether a retry could double-post."""
    from datetime import datetime, timedelta, timezone
    try:
        data = _request(
            "get",
            f"{GRAPH_BASE}/{os.environ['IG_USER_ID']}/media",
            "Recent posts check",
            retries=2,
            params={"fields": "caption,timestamp", "limit": 30, "access_token": os.environ["IG_ACCESS_TOKEN"]},
        )
    except InstagramError as e:
        if strict:
            raise
        print(f"::warning::Duplicate check could not run ({e}); posting without it")
        return False
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    for item in data.get("data", []):
        try:
            when = datetime.strptime(item["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
        except (KeyError, ValueError):
            continue
        if when >= cutoff and (item.get("caption") or "").strip() == caption.strip():
            return True
    return False


def _print_dry_run(image_url: str, caption: str, slot: str, why: str) -> None:
    print(f"[{slot}] DRY RUN ({why}) -- would publish:")
    print(f"  image_url: {image_url}")
    print(f"  caption:\n{caption}")


def publish_or_dry_run(image_url: str, caption: str, slot: str) -> None:
    if dry_run_requested():
        _print_dry_run(image_url, caption, slot, "DRY_RUN is set")
        return
    if not is_configured():
        if os.environ.get("GITHUB_ACTIONS") == "true":
            raise InstagramError(
                "IG_USER_ID / IG_ACCESS_TOKEN are not set as repository secrets. "
                "Refusing to treat this as a successful run."
            )
        _print_dry_run(image_url, caption, slot, "IG_USER_ID/IG_ACCESS_TOKEN not set")
        return

    username = verify_token()
    if already_posted(caption):
        print(f"::warning::[{slot}] SKIPPED, nothing posted: this exact post is already on @{username} from the last 36 hours")
        return
    wait_for_image(image_url)
    result = publish_image(image_url, caption)
    print(f"[{slot}] Published to @{username}: {result}")
