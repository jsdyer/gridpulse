"""Check the result collection generated from the checked-in data."""
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
import sys
import unittest
from urllib.parse import urlsplit
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build import build


class Canonicals(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []
    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "link" and values.get("rel") == "canonical":
            self.urls.append(values.get("href"))


class ResultPagesTests(unittest.TestCase):
    def test_sitemap_pages_resolve_and_are_self_canonical(self):
        with TemporaryDirectory() as name:
            stage = Path(name)
            shutil.copytree(ROOT / "web", stage / "web")
            for name in ("tool.json", "README.md"):
                shutil.copyfile(ROOT / name, stage / name)
            build(stage)
            output = stage / "dist"
            ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
            tree = ElementTree.parse(output / "sitemap.xml")
            urls = [node.text for node in tree.findall(f"{ns}url/{ns}loc")]
            self.assertGreater(len(urls), 1)
            self.assertEqual(len(set(urls)), len(urls))
            prefix = urlsplit(urls[0]).path
            self.assertTrue(prefix.endswith("/records/"))
            self.assertIn("https://coolcode.ca/gridpulse/carbon/",urls)
            self.assertIn("https://coolcode.ca/gridpulse/france/",urls)
            self.assertIn("https://coolcode.ca/gridpulse/finland/",urls)
            self.assertIn("https://coolcode.ca/gridpulse/monthly-generation/ontario/",urls)
            self.assertIn("https://coolcode.ca/gridpulse/monthly-generation/quebec-bc-hydro-2026-08/",urls)
            for url in urls:
                with self.subTest(url=url):
                    parsed = urlsplit(url)
                    self.assertFalse(parsed.query or parsed.fragment)
                    relative = parsed.path.removeprefix("/gridpulse/")
                    html = (output / relative / "index.html").read_text()
                    head = Canonicals()
                    head.feed(html)
                    self.assertEqual(head.urls, [url])
                    self.assertIn("<h1>", html)
                    if relative not in ("", "records/"):
                        self.assertIn("<table>", html)
