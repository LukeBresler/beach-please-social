"""
Writes today's live ranking to rank/<YYYY-MM-DD>.json for the daily carousel task.

The carousel task runs in a cloud session that cannot reach Supabase or run the
JavaScript site, so it pushes rank-requests/<date>.txt, the 'Beach, Please! ranking'
workflow runs this script on GitHub, and the task reads the JSON it commits.
Scores use beach_data.rank_all, the same scoring as the app. Read-only on Supabase.
"""

import json
import os
import sys
from datetime import datetime, timezone

from beach_data import rank_all
from supabase_client import fetch_latest_conditions


def main(date: str) -> None:
    os.makedirs("rank", exist_ok=True)
    out = {"date": date, "generated_at": datetime.now(timezone.utc).isoformat()}
    try:
        c = fetch_latest_conditions()
    except Exception as e:  # noqa: BLE001
        out["error"] = f"could not fetch live conditions: {type(e).__name__}: {e}"
        json.dump(out, open(f"rank/{date}.json", "w"), indent=1, ensure_ascii=False)
        print(out["error"])
        return
    out["conditions"] = c
    spots = []
    for r in rank_all(c):
        b = r["beach"]
        spots.append({
            "name": b.name,
            "kind": "Tidal pool" if b.type == "pool" else "Beach",
            "score": r["score"],
            "protected_now": c["wind_direction"] in b.sheltered_from,
            "protected_from": b.sheltered_from,
            "sea_temp": r["water_temp"],
            "ocean_side": b.ocean_side,
            "blue_flag": b.blue_flag,
            "lifeguards": b.lifeguards,
            "changerooms_facilities": b.facilities,
            "accessible": b.accessible,
            "tide_relevance": b.tide_relevance,
            "dog_policy": b.dog_policy,
            "description": b.description,
        })
    out["spots"] = spots
    json.dump(out, open(f"rank/{date}.json", "w"), indent=1, ensure_ascii=False)
    print(json.dumps({k: out[k] for k in ("date", "conditions")}, ensure_ascii=False))
    for s in spots[:8]:
        print(s["score"], s["name"], s["kind"], "protected" if s["protected_now"] else "")


if __name__ == "__main__":
    main(sys.argv[1])
