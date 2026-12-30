#!/usr/bin/env python3
"""Live scanner session with Auto-add on: Chromium's fake camera shows a table, a hand swapping cards in and out, a card
lying half in view, then an empty table. Exactly the cards shown must be added, once each and in order, soon after each
is still, and the picture model must rest while nothing changes (that's what heats phones). Two sessions side by side.
Needs internet. Run: python3 build/tests/scan_smooth_test.py [page, default index.html]   (~1 min)"""
import asyncio, io, json, os, random, re, subprocess, sys, tempfile, time, urllib.request
from PIL import Image, ImageDraw, ImageFilter
from playwright.async_api import async_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
PAGE = sys.argv[1] if len(sys.argv) > 1 else "index.html"
RC = "https://cmsassets.rgpub.io/sanity/images/dsfx7636/game_data_live/"
FPS, W, H = 30, 720, 960
PORT = "8797" if PAGE == "index.html" else "8798"

UPRIGHT = """{ const m = navigator.mediaDevices, g = m.getUserMedia.bind(m);
  m.getUserMedia = c => { const v = {...c.video}; [v.width, v.height] = [v.height, v.width]; return g({...c, video: v}); }; }"""      # like a phone held upright; the fake camera would crop the picture instead

def cards():
    s = open(os.path.join(ROOT, "cards.js"), encoding="utf-8").read()
    return json.loads(re.search(r"RB_CARDS\s*=\s*(\[.*\])", s, re.S).group(1).rstrip(";"))

def pic(c, w=470):
    raw = urllib.request.urlopen(f"{RC}{c['img']}?accountingTag=RB&fm=png&w=744", timeout=30).read()
    im = Image.open(io.BytesIO(raw)).convert("RGB"); return im.resize((w, w * 1039 // 744))

def session(ims, stray, rnd, path):
    """returns [second each card is still], and the second the empty table starts"""
    bg = Image.new("RGB", (W, H), (96, 78, 60)); d = ImageDraw.Draw(bg)
    for i in range(0, W, 9): d.line([(i, 0), (i + 25, H)], fill=(88 + rnd.randint(0, 20), 72, 55), width=3)
    fr = [bg] * FPS; still = []
    def at(im, x, hand):
        f = bg.copy(); f.paste(im, (int(x), (H - im.height) // 2 + 6))
        if hand: ImageDraw.Draw(f).rounded_rectangle([x + im.width - 60, H * .55, x + im.width + 300, H * .68], 40, fill=(205, 155, 125))
        return f
    def slide(im, a, b, n):
        for i in range(n): fr.append(at(im, a + (b - a) * (i + 1) / n, True).filter(ImageFilter.BoxBlur(7)))
    for im in ims:
        im = im.rotate(rnd.uniform(-3, 3), expand=True, fillcolor=(90, 74, 57), resample=Image.BICUBIC); mid = (W - im.width) / 2
        slide(im, W, mid, FPS * 2 // 3); still.append(len(fr) / FPS)
        for i in range(FPS * 5): fr.append(at(im, mid + (i // 10 % 2), False))      # a slightly shaky hand
        slide(im, mid, W, FPS // 2)
    s = at(stray, W * .72, False); fr += [s] * (FPS * 4); empty = len(fr) / FPS; fr += [bg] * (FPS * 14)
    with open(path, "wb") as f:
        for x in fr: b = io.BytesIO(); x.save(b, "JPEG", quality=85); f.write(b.getvalue())
    return still, empty

async def main():
    rnd = random.Random(31); C = [c for c in cards() if c.get("img") and not c.get("imgBase") and not c.get("token") and c["type"] not in ("Battlefield", "Rune")]
    tmp = tempfile.mkdtemp(); bad = []; errs = []
    srv = subprocess.Popen([sys.executable, "-m", "http.server", PORT], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(1)
    async def h(r):
        u = r.request.url
        if "supabase-js" in u: return await r.fulfill(path=os.path.join(HERE, "fake_supabase.js"), content_type="application/javascript")
        if "fonts.g" in u: return await r.abort()
        await r.continue_()
    async def one(pw, n, pick):
        mj = os.path.join(tmp, f"cam{n}.mjpeg"); still, empty = session([pic(c) for c in pick[:4]], pic(pick[4]), random.Random(n), mj)
        b = await pw.chromium.launch(args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", f"--use-file-for-fake-video-capture={mj}"])
        ctx = await b.new_context(viewport={"width": 390, "height": 844}, permissions=["camera"]); await ctx.add_init_script(UPRIGHT); pg = await ctx.new_page()
        pg.on("pageerror", lambda e: errs.append(str(e))); await pg.route("**/*", h)
        await pg.goto(f"http://127.0.0.1:{PORT}/{PAGE}"); await pg.wait_for_timeout(800); await pg.click("#t-packs")
        await pg.evaluate("""async () => { const m = await import('./scan-ai.js'); await m.load(); const c = document.createElement('canvas'); c.width = c.height = 99; await m.vector(c);
          window.__adds = []; let n = 0; const post = Worker.prototype.postMessage; window.__runs = [];
          Worker.prototype.postMessage = function(d, ...a){ if (d && d.px) __runs.push(performance.now()); return post.call(this, d, ...a); };
          const v = document.getElementById('sc-video'); v.addEventListener('playing', () => { window.__t0 ||= performance.now(); });
          setInterval(() => { const p = JSON.parse(localStorage.getItem('rb-pack') || '[]'); while (n < p.length) __adds.push([p[n++], performance.now()]); }, 50); }""")
        await pg.evaluate("document.getElementById('sc-auto').click()"); await pg.click("#sc-open")
        await pg.wait_for_function("() => window.__t0", timeout=20000); await pg.wait_for_timeout(int((empty + 13) * 1000))
        t0, adds, runs, rests = await pg.evaluate("[__t0, __adds, __runs, document.documentElement.classList.contains('scanning')]")
        await pg.click("#sc-close"); await b.close()
        byid = {c["id"]: c["name"] for c in cards()}; got = [byid[i] for i, _ in adds]; want = [c["name"] for c in pick[:4]]
        lag = [round((t - t0) / 1000 - s, 1) for (_, t), s in zip(adds, still)]; runs = [(t - t0) / 1000 for t in runs]
        idle = sum(empty + 3 < t < empty + 13 for t in runs)
        ok = got == want and (not lag or max(lag) < 2.5) and idle <= 6 and len(runs) <= 45
        print(f"{'OK  ' if ok else 'WRONG'} session {n}: added {got}{'' if got == want else f' (shown: {want})'}; seconds after each was still {lag}; model runs {len(runs)} in {empty + 13:.0f} s, {idle} in 10 s of empty table", flush=True)
        if not ok: bad.append(n)
    try:
        async with async_playwright() as pw: await asyncio.gather(*[one(pw, n, rnd.sample(C, 5)) for n in (1, 2)])
    finally: srv.terminate()
    print("errors:", errs or "none"); return 1 if bad or errs else 0

if __name__ == "__main__": sys.exit(asyncio.run(main()))
