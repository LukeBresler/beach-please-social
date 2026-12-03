"""Daily carousel slide generator (4 slides, 1080x1350). Usage: python3 carousel_slides.py data.json OUTDIR -> OUTDIR/1.png..4.png. Fonts from assets/fonts."""
import json, sys
from PIL import Image, ImageDraw, ImageFont

import os
F = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "fonts") + "/"
def font(name, size): return ImageFont.truetype(F + name, size)
B, M, R = "Poppins-Bold.ttf", "Poppins-Medium.ttf", "Poppins-Regular.ttf"
SCRIPT = "Sacramento-Regular.ttf"
PINK, TEAL, NAVY, YEL = (255, 61, 139), (0, 150, 175), (7, 52, 71), (255, 243, 176)
CREAM_YEL = (255, 222, 122)
W, H = 1080, 1350

def wrap(d, text, f, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= width: cur = t
        else: lines.append(cur); cur = w
    if cur: lines.append(cur)
    return lines

WEBSITE = "beachpleaseapp.co.za"

def wordmark(d, x, y, color):
    d.text((x, y), "Beach, please!", font=font(SCRIPT, 80), fill=color)

def slide1(data, out):
    im = Image.new("RGB", (W, H)); d = ImageDraw.Draw(im)
    for yy in range(H):
        t = yy / H
        c = tuple(int(TEAL[i] * (1 - t) + NAVY[i] * t) for i in range(3))
        d.line([(0, yy), (W, yy)], fill=c)
    wordmark(d, 80, 40, "white")
    f = font(M, 32); d.text((W - 80 - d.textlength(data["date"], font=f), 72), data["date"], font=f, fill="white")
    d.text((80, 140), "Today's top 3", font=font(B, 110), fill="white")
    d.text((80, 300), data["wind_line"], font=font(M, 34), fill=CREAM_YEL)
    y = 380
    for s in data["spots"]:
        d.rounded_rectangle([80, y, W - 80, y + 215], 28, fill="white")
        cx, cy = 145, y + 65
        d.ellipse([cx - 38, cy - 38, cx + 38, cy + 38], fill=PINK)
        n = str(s["rank"]); fn = font(B, 40)
        d.text((cx - d.textlength(n, font=fn) / 2, cy - 28), n, font=fn, fill="white")
        d.text((208, y + 25), s["name"], font=font(B, 50), fill=NAVY)
        sc = f'{s["score"]}%'; fs = font(B, 66)
        d.text((W - 110 - d.textlength(sc, font=fs), y + 22), sc, font=fs, fill=PINK)
        d.text((208, y + 120), f'{s["kind"].upper()}  ·  PROTECTED FROM {s["protected_from"]}', font=font(M, 26), fill=TEAL)
        d.text((208, y + 155), f'Sea {s["temp"]}', font=font(R, 28), fill=NAVY)
        y += 237
    d.rounded_rectangle([80, y + 10, 662, y + 60], 25, fill=YEL)
    d.text((104, y + 16), "SWIPE FOR THE STORY BEHIND EACH  >", font=font(B, 28), fill=NAVY)
    d.text((80, H - 90), f"Live scores at {WEBSITE}", font=font(M, 30), fill="white")
    im.save(out)

def tick(d, x, y, ok):
    d.ellipse([x, y, x + 44, y + 44], fill=TEAL if ok else PINK)
    if ok: d.line([(x + 11, y + 23), (x + 19, y + 31), (x + 34, y + 14)], fill="white", width=6)
    else:
        d.line([(x + 14, y + 14), (x + 30, y + 30)], fill="white", width=6)
        d.line([(x + 30, y + 14), (x + 14, y + 30)], fill="white", width=6)

def spot_slide(data, s, out):
    im = Image.new("RGB", (W, H), YEL); d = ImageDraw.Draw(im)
    wordmark(d, 80, 40, NAVY)
    top = f'{data["date"]}  ·  PICK #{s["rank"]} OF 3'; f = font(M, 28)
    d.text((W - 80 - d.textlength(top, font=f), 72), top, font=f, fill=NAVY)
    k = s["kind"].upper(); fk = font(B, 28); kw = d.textlength(k, font=fk)
    d.rounded_rectangle([80, 150, 80 + kw + 48, 196], 23, fill=NAVY)
    d.text((104, 154), k, font=fk, fill=YEL)
    size = 84
    while d.textlength(s["name"], font=font(B, size)) > 650: size -= 2
    d.text((80, 225 + (84 - size) // 2), s["name"], font=font(B, size), fill=PINK)
    d.ellipse([800, 150, 1000, 350], fill=PINK)
    sc = f'{s["score"]}%'; fs = font(B, 66)
    d.text((900 - d.textlength(sc, font=fs) / 2, 195), sc, font=fs, fill="white")
    fl = font(M, 22); d.text((900 - d.textlength("SCORE", font=fl) / 2, 282), "SCORE", font=fl, fill="white")
    cols = [("SEA", s["temp"]), ("PROTECTED FROM", s["protected_from"]), ("WIND NOW", s["wind"])]
    for i, (lab, val) in enumerate(cols):
        x = 80 + i * 307
        d.text((x, 395), lab, font=font(M, 24), fill=TEAL)
        d.text((x, 428), val, font=font(B, 38), fill=NAVY)
    d.rounded_rectangle([80, 495, W - 80, 870], 32, fill=NAVY)
    lab = s["story_label"].upper(); fl = font(B, 26); lw = d.textlength(lab, font=fl)
    d.rounded_rectangle([112, 522, 112 + lw + 44, 564], 21, fill=PINK)
    d.text((134, 526), lab, font=fl, fill="white")
    fstory = font(M, 42); y = 585
    for line in wrap(d, s["story"], fstory, 840):
        d.text((112, y), line, font=fstory, fill="white"); y += 54
    fx = font(R, 30)
    for line in wrap(d, s["story_extra"], fx, 840):
        d.text((112, y + 8), line, font=fx, fill=CREAM_YEL); y += 40
    s["_story_bottom"] = y + 8
    for i, (ok, text) in enumerate(s["rows"]):
        x = 80 + (i % 2) * 470; yy = 900 + (i // 2) * 120
        d.rounded_rectangle([x, yy, x + 450, yy + 100], 24, fill="white")
        tick(d, x + 22, yy + 28, ok)
        d.text((x + 82, yy + 30), text, font=font(M, 30), fill=NAVY)
    d.rectangle([0, H - 120, W, H], fill=TEAL)
    d.text((80, H - 82), f"Live scores at {WEBSITE}", font=font(M, 30), fill="white")
    im.save(out)
    return s["_story_bottom"]

data = json.load(open(sys.argv[1])); out = sys.argv[2]
slide1(data, f"{out}/1.png")
for s in data["spots"]:
    b = spot_slide(data, s, f'{out}/{s["rank"] + 1}.png')
    print(s["name"], "story bottom", b, "(card ends 845)")
