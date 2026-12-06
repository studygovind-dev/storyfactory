#!/usr/bin/env python3
"""
Money Mind Health: one picture post (a tip card) to the Facebook Page.
Gemini writes a short tip, Pillow draws a 1080x1350 card, Graph API posts it as a photo.
Used 3 times a day between the videos (health.yml). A marker series/health/<date>_p<N>.sent avoids repeats.

Usage: python pipeline/mmh_photo.py [--n 1] [--dry]
"""
import argparse, datetime, io, os, subprocess, sys, textwrap
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_episode import ROOT, load_dotenv  # noqa: E402
from write_story import ask_gemini  # noqa: E402
from post_social import GRAPH  # noqa: E402

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
HEALTH = ROOT / "series" / "health"
PILLARS = {
    "Health": ((18, 94, 74), (6, 40, 40), (255, 214, 102), "General information, not medical advice."),
    "Mind": ((76, 52, 140), (24, 18, 64), (255, 190, 120), "Take what helps you, leave the rest."),
    "Money": ((20, 70, 130), (8, 24, 60), (120, 235, 170), "Education only, not investment advice."),
}
W, H = 1080, 1350
TAGS = {"Health": "#health #healthtips #wellness #healthyliving #fitness #yoga #healthyhabits",
        "Mind": "#mindset #mentalhealth #selfgrowth #motivation #positivity #mindfulness #psychology",
        "Money": "#moneytips #personalfinance #savemoney #financialfreedom #moneymindset #investing #budgeting"}


def font(size):
    for f in ("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", "arialbd.ttf",
              "C:/Windows/Fonts/arialbd.ttf"):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            continue
    return ImageFont.load_default()


def wrap(d, text, f, max_w):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    return lines + ([cur] if cur else [])


def draw_card(pillar, headline, points, ask, out):
    c1, c2, accent, disc = PILLARS[pillar]
    img = Image.new("RGB", (W, H), c1)
    px = img.load()
    for y in range(H):
        t = y / (H - 1)
        row = tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))
        for x in range(W):
            px[x, y] = row
    d = ImageDraw.Draw(img)
    chip = font(38)
    d.rounded_rectangle([70, 70, 70 + d.textlength(pillar.upper(), font=chip) + 60, 140], radius=35, fill=accent)
    d.text((100, 80), pillar.upper(), font=chip, fill=(15, 18, 40))
    size = 84
    while size > 50:
        hf = font(size)
        hl = wrap(d, headline, hf, W - 140)
        if len(hl) <= 4:
            break
        size -= 6
    y = 200
    for ln in hl:
        d.text((70, y), ln, font=hf, fill=accent)
        y += int(size * 1.2)
    y += 40
    pf = font(46)
    for i, p in enumerate(points, 1):
        lines = wrap(d, p, pf, W - 220)
        d.ellipse([70, y + 4, 130, y + 64], fill=accent)
        d.text((88, y + 8), str(i), font=font(40), fill=(15, 18, 40))
        for ln in lines:
            d.text((160, y), ln, font=pf, fill=(255, 255, 255))
            y += 58
        y += 34
    qf = font(44)
    ql = wrap(d, ask, qf, W - 140)
    qy = H - 250 - len(ql) * 54
    d.line([70, qy - 24, W - 70, qy - 24], fill=accent, width=4)
    for ln in ql:
        d.text((70, qy), ln, font=qf, fill=(255, 255, 255))
        qy += 54
    d.text((70, H - 130), "Follow  Money Mind & Health", font=font(40), fill=accent)
    d.text((70, H - 75), disc, font=font(28), fill=(200, 205, 225))
    img.save(out)


PROMPT = """You write picture posts for the Facebook Page "Money Mind & Health" (audience: India, 20-45).
Pillar: {pillar}. Write ONE useful, surprising tip as a text card. Simple clear English with a few easy Hindi words
(Hinglish in Roman letters is fine). Safe: no medical claims, no named stocks or products, no guarantees.
Return ONLY JSON: {{"headline": "5-10 words, curious, specific", "points": ["3 or 4 short concrete points, each under 14 words"],
"ask": "one short question that makes people comment, under 12 words", "caption": "2 short lines",
"hashtags": ["4 specific hashtags"]}}
Do NOT reuse these topics:
{used}"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=0, help="photo slot number 1-3 (0 = next unsent)")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    load_dotenv()
    now = datetime.datetime.now(IST)
    day = now.date().isoformat()
    n = a.n or next((i for i in (1, 2, 3) if not (HEALTH / f"{day}_p{i}.sent").exists()), 0)
    if not n or ((HEALTH / f"{day}_p{n}.sent").exists() and not a.dry):
        print("All picture posts for today are done.")
        return
    pillar = list(PILLARS)[(now.date().toordinal() + n) % 3]
    log = HEALTH / "photo_titles.txt"
    used = "\n".join(log.read_text(encoding="utf-8").splitlines()[-80:]) if log.exists() else "none"
    tip = ask_gemini(PROMPT.format(pillar=pillar, used=used))
    out = ROOT / "output" / f"{day}_p{n}.png"
    out.parent.mkdir(exist_ok=True)
    draw_card(pillar, tip["headline"], tip["points"][:4], tip["ask"], out)
    tags = " ".join(h if h.startswith("#") else "#" + h for h in tip.get("hashtags", [])[:4]) + " " + TAGS[pillar]
    caption = f"{tip['headline']}\n\n{tip.get('caption', '')}\n\n{tip['ask']} 👇\n\n{tags}"[:2000]
    if a.dry:
        print(caption, "\nsaved", out)
        return
    page, token = os.environ.get("MM_FB_PAGE_ID", "").strip(), os.environ.get("MM_FB_PAGE_TOKEN", "").strip()
    if not (page and token):
        sys.exit("MM_FB_PAGE_ID / MM_FB_PAGE_TOKEN not set")
    with open(out, "rb") as fh:
        r = requests.post(f"{GRAPH}/{page}/photos", data={"caption": caption, "access_token": token},
                          files={"source": fh}, timeout=180)
    if not r.ok:
        sys.exit(f"Facebook photo failed ({r.status_code}): {r.text[:300]}")
    print("Photo posted:", r.json())
    with open(log, "a", encoding="utf-8") as fh:
        fh.write(tip["headline"] + "\n")
    (HEALTH / f"{day}_p{n}.sent").write_text(now.isoformat() + "\n")
    subprocess.run(["git", "add", "series/health"], cwd=ROOT)
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT).returncode:
        subprocess.run(["git", "commit", "-q", "-m", f"Photo post {n} for {day}"], cwd=ROOT)
        for _ in range(3):
            if subprocess.run(["git", "push", "-q"], cwd=ROOT).returncode == 0:
                break
            subprocess.run(["git", "pull", "-q", "--rebase"], cwd=ROOT)


if __name__ == "__main__":
    main()
