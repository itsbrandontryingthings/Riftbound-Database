"""First visit = Page size S, CAD + USD, grid, card size S (desktop and phone); saved choices survive a new visit."""
import asyncio, pathlib, tempfile
from playwright.async_api import async_playwright

URL = (pathlib.Path(__file__).resolve().parents[2] / "index.html").as_uri()
ALL = ["ui-s", "ui-m", "ui-l", "c-both", "c-cad", "c-usd", "v-grid", "v-list", "sz-s", "sz-m", "sz-l"]
PRESSED = "ids => ids.filter(i => document.getElementById(i).getAttribute('aria-pressed') === 'true')"

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for name, w, hgt in [("desktop", 1400, 900), ("phone", 390, 844)]:
            ctx = await b.new_context(viewport={"width": w, "height": hgt})
            await ctx.route("http*://**", lambda r: r.abort())
            pg = await ctx.new_page()
            await pg.goto(URL); await pg.wait_for_selector("#list .tile")
            got = await pg.evaluate(PRESSED, ALL)
            assert got == ["ui-s", "c-both", "v-grid", "sz-s"], (name, got)
            assert await pg.evaluate("document.documentElement.scrollWidth <= innerWidth"), f"{name}: page too wide"
            shot = pathlib.Path(tempfile.gettempdir()) / f"defaults-{name}.png"
            await pg.screenshot(path=str(shot))
            await pg.evaluate("['ui-m','c-usd','v-list','sz-l'].forEach(i => document.getElementById(i).click())")
            await pg.close()
            pg = await ctx.new_page()   # a new tab is a new visit
            await pg.goto(URL); await pg.wait_for_selector("#list .card")
            got = await pg.evaluate(PRESSED, ALL)
            assert got == ["ui-m", "c-usd", "v-list", "sz-l"], (name, "saved choices", got)
            print(name, "ok"); await ctx.close()
        await b.close()

asyncio.run(main())
