#!/usr/bin/env python3
"""
newsletter_images.py — Render compass and chart PNGs for the newsletter.

Runs 03_website.py first to get a fresh index.html, then opens it with
Playwright at 600px / 2x scale and captures:
  build/newsletter/compass.png   — compass SVG, transparent background
  build/newsletter/chart.png     — legend + axes + graph, white background
  build/newsletter/newsletter.json — key values from the rendered page
"""
import asyncio
import json
import subprocess
import sys
from pathlib import Path

ROOT    = Path(__file__).parent.parent
DOCS    = ROOT / "docs"
OUT_DIR = ROOT / "build" / "newsletter"


async def run() -> None:
    # 1. Rebuild index.html so the images reflect today's data
    print("Building index.html…")
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "03_website.py")],
        cwd=ROOT,
    )
    if result.returncode != 0:
        sys.exit(f"03_website.py failed (exit {result.returncode})")

    index_path = DOCS / "index.html"
    if not index_path.exists():
        sys.exit("docs/index.html missing after build")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    url = index_path.as_uri()

    from playwright.async_api import async_playwright  # noqa: PLC0415

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        ctx = await browser.new_context(
            viewport={"width": 600, "height": 900},
            device_scale_factor=2,
        )
        page = await ctx.new_page()
        await page.goto(url, wait_until="load")

        # Wait until Plotly has drawn the SVG and the compass is populated
        await page.wait_for_function(
            "document.querySelector('#graph svg') !== null"
        )
        await page.wait_for_function(
            "document.getElementById('g').innerHTML.length > 200"
        )
        # Let fonts and the final paint settle
        await page.wait_for_timeout(400)

        # 2. Read DOM values from the rendered page
        data = await page.evaluate("""() => ({
            date:         (document.getElementById('d1').textContent || '').trim(),
            forecast_for: (document.getElementById('d2').textContent || '').trim(),
            usdcny:       (document.getElementById('fx').textContent || '').trim(),
            verdict:      (document.getElementById('verdict').textContent || '').trim(),
            track_record: (document.getElementById('track').textContent || '').trim(),
        })""")

        # 3. chart.png — hide the button bar, screenshot the chart section
        await page.evaluate(
            "document.querySelector('.bar').style.display = 'none'"
        )
        chart_png = OUT_DIR / "chart.png"
        await page.locator("section.chart").screenshot(path=str(chart_png))

        # 4. compass.png — transparent background, clipped to the SVG element
        await page.evaluate("""() => {
            document.documentElement.style.background = 'transparent';
            document.body.style.background = 'transparent';
            const hero = document.querySelector('.hero');
            if (hero) hero.style.background = 'transparent';
            const dial = document.querySelector('.dial');
            if (dial) dial.style.background = 'transparent';
        }""")
        compass_png = OUT_DIR / "compass.png"
        await page.locator("#g").screenshot(
            path=str(compass_png),
            omit_background=True,
        )

        await browser.close()

    # 5. Validate (track_record may legitimately be empty)
    for key in ("date", "forecast_for", "usdcny", "verdict"):
        if not data.get(key):
            sys.exit(f"ERROR: '{key}' is empty in rendered page")

    json_path = OUT_DIR / "newsletter.json"
    json_path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    for f in (compass_png, chart_png, json_path):
        if not f.exists():
            sys.exit(f"ERROR: output file missing: {f}")
        print(f"  {f.name}: {f.stat().st_size:,} bytes")

    print("Done. Review build/newsletter/ before committing.")


if __name__ == "__main__":
    asyncio.run(run())
