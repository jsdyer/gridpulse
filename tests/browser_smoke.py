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
                browser.close()
        finally:
            server.shutdown()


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



if __name__ == "__main__":
    main()
