#!/usr/bin/env python3
"""The scanner when things go wrong: the picture model stops answering, its files don't load the first time, the camera
is taken away, the scanner is closed and opened again while the camera is still starting. It must get going again by
itself and never leave a camera running. Scan Now never overlaps a live look, and nothing is added when the scanner is
closed before the answer comes, or when only the text was read and it isn't sure. Also: nothing behind the scanner is drawn or checked while it's open, This Pack
and the totals are right after closing, and the camera rests after a minute without a new card.
Needs internet. Run: python3 build/tests/scan_faults_test.py [page, default index.html]   (~1 min)"""
import asyncio, io, json, os, re, subprocess, sys, tempfile, time, urllib.request
from PIL import Image
from playwright.async_api import async_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", "..")); PORT = "8796"
PAGE = sys.argv[1] if len(sys.argv) > 1 else "index.html"
RC = "https://cmsassets.rgpub.io/sanity/images/dsfx7636/game_data_live/"
UPRIGHT = """{ const m = navigator.mediaDevices, g = m.getUserMedia.bind(m); window.__cams = []; window.__camWait = 0; window.__lock = 0;
  m.getUserMedia = async c => { const v = {...c.video}; [v.width, v.height] = [v.height, v.width]; await new Promise(r => setTimeout(r, __camWait)); const s = await g({...c, video: v}); __cams.push(s); return s; };
  Object.defineProperty(navigator, 'wakeLock', {value: {request: async () => { __lock++; return {release: async () => { __lock--; }}; }}}); }"""
LIVE = "__cams.filter(s => s.getTracks().some(t => t.readyState === 'live')).length"
FOUND = "() => !document.getElementById('sc-res').hidden"

async def main():
    s = open(os.path.join(ROOT, "cards.js"), encoding="utf-8").read(); cards = json.loads(re.search(r"RB_CARDS\s*=\s*(\[.*\])", s, re.S).group(1).rstrip(";"))
    card = next(c for c in cards if c.get("img") and not c.get("imgBase") and c["type"] == "Unit"); tmp = tempfile.mkdtemp(); mj = os.path.join(tmp, "cam.mjpeg")
    im = Image.open(io.BytesIO(urllib.request.urlopen(f"{RC}{card['img']}?accountingTag=RB&fm=png&w=744", timeout=30).read())).convert("RGB").resize((470, 656))
    bg = Image.new("RGB", (720, 960), (96, 78, 60)); bg.paste(im, (125, 152)); b = io.BytesIO(); bg.save(b, "JPEG", quality=88); open(mj, "wb").write(b.getvalue() * 20)
    srv = subprocess.Popen([sys.executable, "-m", "http.server", PORT], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(1); bad, errs = [], []
    def check(what, ok, more=""):
        print(("OK    " if ok else "WRONG ") + what, more, flush=True)
        if not ok: bad.append(what)
    async def page(pw, fail=None, before=None, hang=None):
        br = await pw.chromium.launch(args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", f"--use-file-for-fake-video-capture={mj}"])
        ctx = await br.new_context(viewport={"width": 390, "height": 844}, permissions=["camera"]); await ctx.add_init_script(UPRIGHT); pg = await ctx.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); left = {fail: 1} if fail else {}; stuck = []
        async def h(r):
            u = r.request.url
            if "supabase-js" in u: return await r.fulfill(path=os.path.join(HERE, "fake_supabase.js"), content_type="application/javascript")
            if "fonts.g" in u: return await r.abort()
            if hang and hang in u and not stuck: stuck.append(u); return      # never answered
            for k in left:
                if k in u and left[k]: left[k] -= 1; return await r.abort()
            await r.continue_()
        await pg.route("**/*", h); await pg.goto(f"http://127.0.0.1:{PORT}/{PAGE}"); await pg.wait_for_timeout(600)
        if before: await pg.evaluate(before)
        await pg.click("#t-packs"); return br, pg
    async def found(pg, t=40000):
        try: await pg.wait_for_function(FOUND, timeout=t); return (await pg.inner_text("#sc-name")) == card["name"]
        except Exception: return False

    async def silent(pw):
        br, pg = await page(pw, before="""() => { const p = Worker.prototype.postMessage; let n = 0; Worker.prototype.postMessage = function(d, ...a){ if (d && d.px && !n++) return; return p.call(this, d, ...a); }; }""")
        await pg.click("#sc-open"); t = time.time(); ok = await found(pg, 60000); check("the model never answers once: started again by itself", ok, f"after {time.time() - t:.0f} s"); await br.close()
    async def stalled(pw):
        br, pg = await page(pw, before="""async () => { const p = Worker.prototype.postMessage; let n = 0; Worker.prototype.postMessage = function(d, ...a){ if (d && !d.px && !n++) return; return p.call(this, d, ...a); }; (await import('./scan-ai.js')).LIMIT.load = 9; }""")
        await pg.click("#sc-open"); await pg.wait_for_timeout(3500); await pg.evaluate("rbScan.usedAt = Date.now() - 61000"); await pg.wait_for_timeout(1500)
        check("the download stalls: the camera still rests after a minute", await pg.evaluate(LIVE) == 0, await pg.inner_text("#sc-msg"))
        await pg.wait_for_function("() => /tap here to try again/.test(document.getElementById('sc-msg').textContent)", timeout=20000); await pg.click("#sc-cam"); t = time.time()
        check("and it loads after trying again", await found(pg), f"after {time.time() - t:.0f} s"); await br.close()
    SLOW = """() => { const p = Worker.prototype.postMessage; window.__slow = 0; window.__now = 0; window.__most = 0;
      Worker.prototype.postMessage = function(d, ...a){ if (!d || !d.px) return p.call(this, d, ...a); __most = Math.max(__most, ++__now);
        this.addEventListener('message', e => { if (e.data.id === d.id) __now--; }); setTimeout(() => p.call(this, d, ...a), __slow); }; }"""
    PACK = "JSON.parse(localStorage.getItem('rb-pack') || '[]').length"
    async def overlap(pw):
        br, pg = await page(pw, before=SLOW); await pg.evaluate("__slow = 5500"); await pg.click("#sc-open"); await pg.wait_for_function("() => __now > 0", timeout=40000)
        await pg.click("#sc-snap"); await pg.click("#sc-snap"); ok = await found(pg); check("Scan Now during a slow look waits for it", ok and await pg.evaluate("__most") == 1, f"at most {await pg.evaluate('__most')} at once"); await br.close()
    async def closed(pw):
        br, pg = await page(pw, before=SLOW); await pg.evaluate("__slow = 2500; document.getElementById('sc-auto').click()"); await pg.click("#sc-open"); await pg.wait_for_function("() => __now > 0", timeout=40000)
        await pg.click("#sc-snap"); await pg.wait_for_timeout(3200)      # the live look has added its card by now, Scan Now is still waiting
        await pg.evaluate("document.getElementById('sc-close').click(); rbScan.lastAuto = ''"); n = await pg.evaluate(PACK); await pg.wait_for_timeout(5500); check("closed before Scan Now answers: nothing more added", await pg.evaluate(PACK) == n, f"{n} before, {await pg.evaluate(PACK)} after")
        await pg.evaluate("__slow = 0"); await pg.click("#sc-open"); ok = await found(pg); await pg.wait_for_timeout(1500); check("opened again: added once", ok and await pg.evaluate(PACK) == n + 1)
        # only the text to go by: a short name on its own (nothing else to back it up) is a question, a long one read exactly is added
        for sure in (False, True):
            r = await pg.evaluate("""async sure => { const s = rbScan, say = t => ({text: t, words: t.split(' ').map((w, i) => ({text: w, confidence: 90, bbox: {x0: i * 90, y0: 10, x1: i * 90 + 80, y1: 60}}))}); let got = null;
              for (const c of RB_CARDS){ const t = c.name; if (c.type !== 'Unit' || !/^[A-Za-z]+ [A-Za-z]+$/.test(c.name)) continue; const m = s.fn.scMatch(say(t)); if (m && !!m.sure === sure){ got = {t, name: m.c.name}; break; } }
              if (!got) return null; s.noAI = true; s.tm = undefined; s.reading = 0; s.worker = {setParameters: async () => {}, recognize: async () => ({data: say(got.t)}), terminate(){}}; s.ready = Promise.resolve(s.worker); s.lastAuto = ''; clearTimeout(s.t); s.paused = false;
              const n = () => JSON.parse(localStorage.getItem('rb-pack')).length, a = n(); document.getElementById('sc-snap').click(); await new Promise(r => setTimeout(r, 900)); return [got.t, got.name, n() - a, document.getElementById('sc-msg').textContent]; }""", sure)
            if r is None: print("skip  no sample text for", "a sure" if sure else "an unsure", "reading")
            else: check(f"text only, {'read well: added' if sure else 'not sure: only a question'}", r[2] == (1 if sure else 0) and (sure or "Is this" in r[3]), str(r))
        await br.close()
    async def nopage(pw):
        br, pg = await page(pw, hang="transformers@", before="""async () => { window.Worker = class { constructor(){ throw new Error('no workers here'); } }; (await import('./scan-ai.js')).LIMIT.load = 8; }""")
        await pg.click("#sc-open"); t = time.time(); check("no background worker and the first download hangs: tried again", await found(pg, 60000) and not await pg.evaluate("!!rbScan.noAI"), f"after {time.time() - t:.0f} s"); await br.close()
    async def reader(pw):
        br, pg = await page(pw); await pg.click("#sc-open"); await found(pg); await pg.evaluate("rbScan.noAI = true; rbScan.tm = undefined; rbScan.worker = {setParameters: async () => {}, recognize: () => new Promise(() => {}), terminate(){ window.__gone = true; }}; rbScan.ready = Promise.resolve(rbScan.worker)")
        await pg.click("#sc-snap"); await pg.wait_for_timeout(1000); busy = await pg.evaluate("rbScan.busy"); await pg.wait_for_timeout(20500)
        check("the text reader freezes: given up after 20 s and replaced", busy and await pg.evaluate("!!window.__gone && !rbScan.hold && !rbScan.reading"), await pg.inner_text("#sc-msg")); await pg.evaluate("rbScan.noAI = false"); await pg.click("#sc-skip"); await pg.evaluate("rbScan.skip = ''")
        for _ in range(3):
            await pg.click("#sc-snap"); await pg.wait_for_timeout(1500)
            if await pg.evaluate("!document.getElementById('sc-res').hidden"): break
        check("and scanning goes on", await found(pg, 30000)); await br.close()
    async def files(pw):
        for f in ("cardvecs.bin", "scan-ai.js"):
            br, pg = await page(pw, fail=f); await pg.click("#sc-open"); t = time.time(); ok = await found(pg); check(f"{f} doesn't load the first time: tried again", ok and not await pg.evaluate("!!rbScan.noAI"), f"after {time.time() - t:.0f} s"); await br.close()
    async def camera(pw):
        br, pg = await page(pw); await pg.evaluate("__camWait = 700"); await pg.click("#sc-open"); await pg.wait_for_timeout(150); await pg.click("#sc-close"); await pg.wait_for_timeout(100); await pg.click("#sc-open"); await pg.wait_for_timeout(2000)
        check("closed and opened again while the camera starts: one camera", await pg.evaluate(LIVE) == 1, f"{await pg.evaluate('__cams.length')} started"); ok = await found(pg); check("and it scans", ok); await pg.wait_for_timeout(2500)
        await pg.evaluate("(() => { const t = rbScan.stream.getVideoTracks()[0]; t.stop(); t.dispatchEvent(new Event('ended')); })()"); await pg.wait_for_timeout(2200); check("camera taken away: it comes back", await pg.evaluate(LIVE) == 1 and await pg.evaluate("!!rbScan.stream"))
        await pg.click("#sc-close"); await pg.click("#sc-open"); await pg.wait_for_timeout(100); await pg.click("#sc-close"); await pg.wait_for_timeout(1500); check("closed while the camera starts: no camera left on", await pg.evaluate(LIVE) == 0 and await pg.evaluate("__lock") == 0)
        await br.close()
    async def calm(pw):
        br, pg = await page(pw); had = await pg.inner_text("#c-copies"); await pg.click("#sc-open"); ok = await found(pg); await pg.evaluate("window.__m = 0; new MutationObserver(l => { __m += l.length; }).observe(document.getElementById('qa-log'), {childList: true})")
        await pg.click("#sc-add"); await pg.click("#sc-add"); await pg.wait_for_timeout(300)
        check("while open: nothing redrawn, no falling snow, screen kept on", ok and await pg.evaluate("__m") == 0 and await pg.evaluate("[...document.querySelectorAll('.xm-fall,.hw-fall,.ny-fall,.cn-fall')].every(e => getComputedStyle(e).display === 'none')") and await pg.evaluate("__lock") == 1 and await pg.evaluate("document.getAnimations().filter(a => a.playState === 'running' && a.effect.getTiming().iterations === Infinity).length") == 0)
        check("camera picture", await pg.evaluate("(v => v.videoWidth * v.videoHeight <= 1280 * 720)(document.getElementById('sc-video'))"), await pg.evaluate("(v => v.videoWidth + 'x' + v.videoHeight)(document.getElementById('sc-video'))"))
        n = await pg.evaluate("rbScan.looks"); await pg.wait_for_timeout(12000); n = await pg.evaluate("rbScan.looks") - n; check("card left there 12 s: the model rests", n <= 2, f"{n} runs")
        await pg.evaluate("rbScan.usedAt = Date.now() - 61000"); await pg.wait_for_timeout(900); check("a minute without a new card: camera off", await pg.evaluate(LIVE) == 0 and "Tap here" in await pg.inner_text("#sc-msg")); await pg.click("#sc-cam"); await pg.wait_for_timeout(1500); check("a tap brings it back", await pg.evaluate(LIVE) == 1)
        await pg.click("#sc-close"); await pg.wait_for_timeout(300); check("after closing: This Pack and the totals are right, camera off", (await pg.inner_text("#qa-count")).startswith("2 cards") and await pg.locator("#qa-log li").count() == 2 and await pg.evaluate("document.getElementById('c-copies').textContent.startsWith('2 ')") and await pg.evaluate(LIVE) == 0 and await pg.evaluate("__lock") == 0, had)
        await br.close()
    try:
        async with async_playwright() as pw: await asyncio.gather(silent(pw), files(pw), camera(pw), calm(pw), stalled(pw), overlap(pw), closed(pw), nopage(pw), reader(pw))
    finally: srv.terminate()
    print("errors:", errs or "none"); return 1 if bad or errs else 0

if __name__ == "__main__": sys.exit(asyncio.run(main()))
