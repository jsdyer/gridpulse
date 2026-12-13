"""Exercise the built tool at its normal project subpath."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import os
import shutil
import tempfile
import threading
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def main():
    screenshots = ROOT / "browser-checks"
    screenshots.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as temporary:
        shutil.copytree(ROOT / "dist", Path(temporary) / ROOT.name)
        handler = partial(SimpleHTTPRequestHandler, directory=temporary)
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(executable_path=os.environ.get("COOLCODE_TEST_CHROMIUM"))
                page = browser.new_page(viewport={"width": 390, "height": 844})
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(f"http://127.0.0.1:{server.server_port}/{ROOT.name}/")
                page.locator("#calculator").wait_for()
                page.locator("#quantiles button").last.click()
                assert "higher in this window" in page.inner_text("#rank")
                page.reload()
                page.locator("#calculator").wait_for()
                exercise(page)
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                page.goto(f"http://127.0.0.1:{server.server_port}/{ROOT.name}/monthly-generation/")
                page.wait_for_function("document.getElementById('cmp-b').options.length > 1")
                page.locator("#cmp-b").select_option("Saskatchewan")
                assert "Saskatchewan" in page.locator("#cmp-caption").inner_text()
                assert page.locator("#cmp-rows tr").count() >= 1
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                assert not errors, errors
                page.screenshot(path=str(screenshots / "mobile.png"), full_page=True)
                for width in (320, 390, 1280):
                    page.set_viewport_size({"width": width, "height": 844})
                    page.goto(f"http://127.0.0.1:{server.server_port}/{ROOT.name}/")
                    page.get_by_role("link", name="Generation mix", exact=True).click()
                    expect(page.locator("#key")).to_contain_text("Spain")
                    expect(page.locator("#key")).to_contain_text("Brazil")
                    page.click("#northern")
                    expect(page.locator("#key")).to_contain_text("Denmark")
                    expect(page.locator("#key")).to_contain_text("Germany")
                    page.click("#bars button[aria-label^='2025,']")
                    expect(page.locator("#numbers strong")).to_have_count(3)
                    assert all(v.endswith("%") for v in page.locator("#numbers strong").all_inner_texts())
                    expect(page.locator("#files a")).to_have_count(11)
                    assert "left=dk" in page.url and "right=de" in page.url
                    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                    page.reload()
                    expect(page.locator("#picked")).to_have_text("2025")
                    page.select_option("#left", "de")
                    expect(page.locator("#right")).to_have_value("dk")
                    page.click("#seasons")
                    expect(page.locator("#key")).to_contain_text("Spain")
                    page.select_option("#area", "bc")
                    page.select_option("#range", "2025")
                    page.select_option("#fuel", "solar")
                    page.click("#bars button:nth-child(7)")
                    expect(page.locator("#picked")).to_have_text("July 2025")
                    expect(page.locator("#numbers")).to_contain_text("British Columbia")
                    assert "when=2025-07" in page.url
                    page.reload()
                    expect(page.locator("#picked")).to_have_text("July 2025")
                    page.select_option("#unit", "gwh")
                    page.select_option("#range", "years")
                    expect(page.locator("#topic")).to_contain_text("GWh")
                    page.locator("#explorer summary:visible").click()
                    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                    page.get_by_role("link", name="Canadian grid", exact=True).click()
                    transmission(page)
                    page.screenshot(path=str(screenshots / f"transmission-{width}.png"), full_page=True)
                    peaks(page)
                page.goto(f"http://127.0.0.1:{server.server_port}/{ROOT.name}/market-data/netherlands/?area=BE")
                expect(page.locator("#area")).to_have_value("BE")
                assert "/market-data/europe/" in page.url
                if page.locator("#kind option[value=forecast]").count():
                    page.select_option("#kind", "forecast")
                    expect(page.locator("#source")).to_contain_text("6.1.b")
                    expect(page.locator("#hours tr")).to_have_count(25)
                for width in (320, 390, 1100):
                    page.set_viewport_size({"width": width, "height": 940})
                    page.goto(f"http://127.0.0.1:{server.server_port}/{ROOT.name}/market-data/europe/?area=NL&date=2026-10-25")
                    page.locator("#graphic svg").wait_for()
                    page.select_option("#compare", "DE")
                    expect(page.locator("#legend span")).to_have_count(2)
                    page.select_option("#scale", "peak")
                    expect(page.locator("#reading")).to_contain_text("%")
                    page.locator("#previous").click()
                    expect(page.locator("#day")).to_have_value("2026-10-24")
                    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                    page.screenshot(path=str(screenshots / f"europe-{width}.png"), full_page=True)
                    page.select_option("#compare", "same")
                    expect(page.locator("#other")).to_be_visible()
                    expect(page.locator("#legend")).to_contain_text("2026-10-17")
                    page.locator("#share").click()
                    expect(page.locator("#compare")).to_have_value("same")
                    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                page.locator('nav.tool-views a[href$="carbon/"]').click()
                for width in (320, 390, 1100):
                    page.set_viewport_size({"width": width, "height": 940})
                    page.click("#example")
                    expect(page.locator("#totals")).to_contain_text("1,570 g")
                    expect(page.locator("#mix")).to_contain_text("83.1%")
                    page.locator("#lows button").last.click()
                    expect(page.locator("#totals")).to_contain_text("502.5 g")
                    expect(page.locator("#window")).to_contain_text("03:30")
                    page.click("#reset")
                    page.click("#all")
                    page.locator("#areas button").first.click()
                    assert page.input_value("#b") != "13"
                    page.select_option("#duration", "48")
                    expect(page.locator("#start")).to_be_disabled()
                    page.fill("#energy", "0")
                    expect(page.locator("#report")).to_be_hidden()
                    page.fill("#energy", "2")
                    expect(page.locator("#report")).to_be_visible()
                    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                assert not errors, errors
                browser.close()
        finally:
            server.shutdown()


def peaks(page):
    page.locator('a[href="../ontario-five-peaks/"]').first.click()
    expect(page.locator('link[rel=canonical]')).to_have_attribute(
        'href', 'https://coolcode.ca/gridpulse/ontario-five-peaks/')
    expect(page.locator('#saving')).to_have_text('$1,309,151.79 less')
    page.locator('[data-hits="0"]').click()
    expect(page.locator('#saving')).to_have_text('$0.00 less')
    page.locator('[data-hour="3"]').click()
    expect(page.locator('#math')).to_contain_text('15 MWh moved')
    page.fill('#base', '2')
    expect(page.locator('#error')).to_be_visible()
    expect(page.locator('#result')).to_be_hidden()
    page.fill('#base', '30')
    page.goto(page.locator('#share').get_attribute('href'))
    expect(page.locator('#base')).to_have_value('30')
    expect(page.locator('#count')).to_contain_text('1 of 5')
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')


def transmission(page):
    page.locator('a[href="./ontario-transmission-rates/"]').click()
    expect(page.locator('link[rel=canonical]')).to_have_attribute(
        'href', 'https://coolcode.ca/gridpulse/ontario-transmission-rates/')
    assert '929519' in page.locator('a[href*="CMWebDrawer"]').get_attribute('href')
    assert '1 January 2026' in page.locator('main').inner_text()
    expect(page.locator('#total')).to_have_text('$217,800.00')
    page.locator('[data-time="10"]').click()
    expect(page.locator('#total')).to_have_text('$198,630.00')
    page.locator('[data-time="0"]').click()
    expect(page.locator('#change')).to_contain_text('$95,850.00 less')
    expect(page.locator('#hours .run')).to_have_attribute('title', '0:00 · 20,000 kW')
    page.locator('#transformer').uncheck()
    expect(page.locator('#total')).to_have_text('$52,550.00')
    page.fill('#extra', '')
    expect(page.locator('#total')).to_have_text('—')
    page.fill('#extra', '25')
    expect(page.locator('#total')).to_have_text('$62,850.00')
    page.locator('#reset').click()
    expect(page.locator('#total')).to_have_text('$217,800.00')
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')


def exercise(page):
    page.locator("#table tbody tr").first.wait_for()
    assert "Control area load" in page.locator("#caption").inner_text()
    page.select_option("#series", "ns")
    expect(page.locator("#feed")).to_have_value("archive")
    expect(page.locator("#caption")).to_contain_text("Net in-province load")
    page.locator("#examples a").first.click()
    expect(page.locator("#date")).not_to_have_value("")
    page.locator("#examples a",has_text="Load snapshots").click()
    expect(page.locator("#feed")).to_have_value("point")
    expect(page.locator("#context")).to_contain_text("Gaps mean no saved sample")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.select_option("#metric", "1")
    assert "Wind generation" in page.locator("#caption").inner_text()
    page.select_option("#feed","peaks")
    expect(page.locator("#caption")).to_contain_text("Daily net peak demand")
    page.select_option("#feed","wind")
    expect(page.locator("#caption")).to_contain_text("MWh")
    page.select_option("#date","2025")
    page.reload()
    expect(page.locator("#date")).to_have_value("2025")
    page.select_option("#feed", "archive")
    expect(page.locator("#caption")).to_contain_text("Net in-province load")
    page.select_option("#series", "pe")
    expect(page.locator("#caption")).to_contain_text("On-island load")
    page.select_option("#metric", "2")
    expect(page.locator("#caption")).to_contain_text("Solar plus battery")
    page.reload()
    expect(page.locator("#series")).to_have_value("pe")
    expect(page.locator("#feed")).to_have_value("archive")
    expect(page.locator("#caption")).to_contain_text("Solar plus battery")
    with page.expect_download() as download:
        page.click("#export")
    assert download.value.suggested_filename.endswith("-observations.csv")
    assert page.locator('#series option').count()==14
    page.select_option('#series','ca')
    expect(page.locator('#caption')).to_contain_text('Generated (MWh)')
    page.select_option('#feed','producers')
    expect(page.locator('#table thead')).to_contain_text('Other industries')
    page.select_option('#series','nu')
    expect(page.locator('#region-story')).to_have_attribute('href','records/nunavut/#shift')
    page.select_option('#feed','producers')
    page.select_option('#metric','2')
    page.select_option('#date','2024')
    expect(page.locator('#table tbody')).to_contain_text('2024-10')
    page.select_option('#series','nb')
    expect(page.locator('#caption')).to_contain_text('NB demand')
    page.select_option('#metric','2')
    page.select_option('#date','2026-11-01')
    page.reload()
    expect(page.locator('#caption')).to_contain_text('Flow to PEI')
    expect(page.locator('#table tbody tr')).to_have_count(25)
    assert 'leave New Brunswick' in page.inner_text('#context')
    page.select_option('#series','qc')
    expect(page.locator('#licence')).to_be_visible()
    page.select_option('#series','nl')
    expect(page.locator('#caption')).to_contain_text('Generated (MWh)')
    page.select_option('#feed','island')
    expect(page.locator('#context')).to_contain_text('Labrador demand and export commitments are excluded')
    page.select_option('#series','nu')
    expect(page.locator('#table thead th')).to_have_count(3)
    expect(page.locator('#curve')).to_be_checked()
    expect(page.locator('#trend')).not_to_be_checked()
    curved = page.locator('#plot').evaluate('c => c.toDataURL()')
    page.uncheck('#curve')
    assert 'curve=0' in page.url
    assert page.locator('#plot').evaluate('c => c.toDataURL()') != curved
    page.reload()
    expect(page.locator('#curve')).not_to_be_checked()
    page.check('#curve')
    page.check('#trend')
    assert 'trend=1' in page.url and 'curve=0' not in page.url
    page.reload()
    expect(page.locator('#trend')).to_be_checked()
    expect(page.locator('#trend-summary')).to_contain_text('Gaps remain unknown')
    with_line = page.locator('#plot').evaluate('c => c.toDataURL()')
    page.uncheck('#trend')
    assert 'trend=' not in page.url
    assert page.locator('#plot').evaluate('c => c.toDataURL()') != with_line
    page.reload()
    expect(page.locator('#trend')).not_to_be_checked()
    page.check('#trend')
    assert 'trend=0' not in page.url
    page.select_option('#date','2025-01')
    expect(page.locator('#trend')).to_be_disabled()
    expect(page.locator('#trend-summary')).to_contain_text('two different times')
    page.select_option('#date','2025')
    expect(page.locator('#trend')).to_be_enabled()
    expect(page.locator('#trend-summary')).to_contain_text('2025-01')
    page.select_option('#feed','wind')
    expect(page.locator('#caption')).to_contain_text('Wind generation (MWh)')
    page.click('#guide')
    expect(page.locator('h1')).to_contain_text('Nunavut')



if __name__ == "__main__":
    main()
