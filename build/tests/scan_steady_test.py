#!/usr/bin/env python3
"""Live scanner, first card: Chromium's fake camera plays a cluttered table, then a card sliding into the frame (moving,
motion-blurred, partly in view), refocusing, then held still. The first card the scanner shows must be the right one,
with nothing wrong shown before it, and it must come up soon after the card is still. Several cards, one browser each.
Also prints, for runes (look alike across domains), the best different card and the gap, from photos.
Needs internet (card images, the picture model). Run: python3 build/tests/scan_steady_test.py [page, default index.html]"""
import asyncio, io, json, os, random, re, subprocess, sys, tempfile, time, urllib.request
from PIL import Image, ImageDraw, ImageFilter
from playwright.async_api import async_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
PAGE = sys.argv[1] if len(sys.argv) > 1 else "index.html"
PART, OF = (int(x) for x in (sys.argv[2] if len(sys.argv) > 2 else "1/1").split("/")); PORT = str(8800 + PART)   # e.g. 2/3: the second third, so parts can run side by side
RC = "https://cmsassets.rgpub.io/sanity/images/dsfx7636/game_data_live/"
FPS = 30

UPRIGHT = """{ const m = navigator.mediaDevices, g = m.getUserMedia.bind(m);
  m.getUserMedia = c => { const v = {...c.video}; [v.width, v.height] = [v.height, v.width]; return g({...c, video: v}); }; }"""      # like a phone held upright; the fake camera would crop the picture instead

def cards():
    s = open(os.path.join(ROOT, "cards.js"), encoding="utf-8").read()
    return json.loads(re.search(r"RB_CARDS\s*=\s*(\[.*\])", s, re.S).group(1).rstrip(";"))

def table(rnd):
    bg = Image.new("RGB", (720, 960), (rnd.randint(60, 170),) * 3); d = ImageDraw.Draw(bg)
    for _ in range(45):
        x, y = rnd.randint(0, 720), rnd.randint(0, 960)
        d.rectangle([x, y, x + rnd.randint(20, 220), y + rnd.randint(20, 220)], fill=tuple(rnd.randint(0, 255) for _ in range(3)))
    return bg

def video(card, rnd, path):
    """1 s table, 1 s card sliding in (motion blur), 0.7 s refocusing, 4 s held still; JPEG frames (MJPEG)"""
    bg = table(rnd); w = 600; c = card.convert("RGB").resize((w, int(w * card.height / card.width))).rotate(rnd.uniform(-4, 4), expand=True, fillcolor=(0, 0, 0))
    cx, cy = (720 - c.width) // 2, (960 - c.height) // 2
    frames = [bg] * FPS
    for i in range(FPS):                                   # slides in from the right, fast then slowing down
        t = (i + 1) / FPS; x = int(720 + (cx - 720) * (1 - (1 - t) ** 2)); f = bg.copy(); f.paste(c, (x, cy + int(40 * (1 - t))))
        frames.append(f.filter(ImageFilter.BoxBlur(max(1, int(14 * (1 - t))))))
    still = bg.copy(); still.paste(c, (cx, cy)); still = still.filter(ImageFilter.GaussianBlur(0.8))
    frames += [still.filter(ImageFilter.GaussianBlur(9 * (1 - i / 21))) for i in range(21)]   # refocusing
    frames += [still] * (FPS * 4)
    with open(path, "wb") as f:
        for fr in frames: b = io.BytesIO(); fr.save(b, "JPEG", quality=80); f.write(b.getvalue())
    return (FPS * 2 + 21) / FPS                             # seconds until the card is sharp and still

def video_warm(card, rnd, path):
    """the card is already in view when the camera starts: 1.2 s of a camera still adjusting (too bright, then too
    dark, out of focus), then the card held still"""
    bg = table(rnd); w = 600; c = card.convert("RGB").resize((w, int(w * card.height / card.width))).rotate(rnd.uniform(-4, 4), expand=True, fillcolor=(0, 0, 0))
    still = bg.copy(); still.paste(c, ((720 - c.width) // 2, (960 - c.height) // 2)); still = still.filter(ImageFilter.GaussianBlur(0.8))
    n = int(FPS * 1.2); frames = []
    for i in range(n):
        t = i / n; gain = 2.6 - 3.2 * t if t < 0.6 else 0.7 + 0.75 * (t - 0.6) / 0.4     # bright -> dark -> normal
        f = still.filter(ImageFilter.GaussianBlur(10 * (1 - t))).point(lambda v, g=gain: min(255, int(v * g)))
        frames.append(f)
    frames += [still] * (FPS * 5)
    with open(path, "wb") as f:
        for fr in frames: b = io.BytesIO(); fr.save(b, "JPEG", quality=80); f.write(b.getvalue())
    return 1.2

async def main():
    rnd = random.Random(11); ALL = cards(); C = [c for c in ALL if c.get("img") and not c.get("token")]
    pick = rnd.sample([c for c in C if c["type"] not in ("Battlefield", "Rune")], 7) + random.Random(4).sample([c for c in C if c["type"] == "Rune"], 2)
    tmp = tempfile.mkdtemp()
    srv = subprocess.Popen([sys.executable, "-m", "http.server", PORT], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(1)
    first_ok = 0; slow = []; errs = []
    try:
        async with async_playwright() as pw:
            async def h(r):
                u = r.request.url
                if "supabase-js" in u: return await r.fulfill(path=os.path.join(HERE, "fake_supabase.js"), content_type="application/javascript")
                if "fonts.g" in u: return await r.abort()
                await r.continue_()
            runs = [(c, k) for c in pick for k in ("slides in", "already in view")][PART - 1::OF]
            for c, kind in runs:
                raw = urllib.request.urlopen(f"{RC}{c['img']}?accountingTag=RB&fm=png&w=744", timeout=30).read()
                mj = os.path.join(tmp, "cam.mjpeg"); ready = (video if kind == "slides in" else video_warm)(Image.open(io.BytesIO(raw)), rnd, mj)
                b = await pw.chromium.launch(args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", f"--use-file-for-fake-video-capture={mj}"])
                ctx = await b.new_context(viewport={"width": 390, "height": 844}, permissions=["camera"]); await ctx.add_init_script(UPRIGHT); pg = await ctx.new_page()
                pg.on("pageerror", lambda e: errs.append(str(e))); await pg.route("**/*", h)
                await pg.add_init_script("""window.__seen = []; new MutationObserver(() => { const n = document.getElementById('sc-name');
                  if (n && !document.getElementById('sc-res').hidden && n.textContent && window.__seen.at(-1) !== n.textContent) window.__seen.push(n.textContent); })
                  .observe(document, {subtree: true, childList: true, characterData: true, attributes: true});""")
                await pg.goto(f"http://127.0.0.1:{PORT}/{PAGE}"); await pg.wait_for_timeout(800)
                await pg.click("#t-packs")
                # the model loads first (once per browser), so the video's clock starts when the camera does
                await pg.evaluate("() => import('./scan-ai.js').then(m => m.load())")
                await pg.click("#sc-open"); t0 = time.time()
                try: await pg.wait_for_function("() => window.__seen.length", timeout=25000)
                except Exception: pass
                took = time.time() - t0
                await pg.wait_for_timeout(1500)
                seen = await pg.evaluate("window.__seen")
                ok = bool(seen) and seen[0] == c["name"]; first_ok += ok
                if ok and took - ready > 3: slow.append(c["name"])
                print(f"{'OK  ' if ok else 'WRONG'} {kind:<15} {c['name'][:30]:<30} first shown: {seen[0] if seen else '(nothing)'}{'' if len(seen) < 2 else '  then ' + ' > '.join(seen[1:])}  after {took:.1f} s (card still at ~{ready:.1f} s)")
                await b.close()
    finally:
        srv.terminate()
    print(f"\nfirst card right {first_ok}/{len(runs)}; slow (over 3 s after the card was still): {slow or 'none'}; errors: {errs or 'none'}")
    return 0 if first_ok == len(runs) and not errs and not slow else 1

if __name__ == "__main__": sys.exit(asyncio.run(main()))
