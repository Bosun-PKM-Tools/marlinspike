import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from marlinspike.spiders.sitemap_spider import SitemapSpider


class TestSitemapSpider(unittest.TestCase):
    def test_parse_sitemap_urls(self):
        xml = """
        <?xml version="1.0" encoding="UTF-8"?>
        <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
          <url>
            <loc>https://example.com/receta/tacos</loc>
          </url>
          <url>
            <loc>https://example.com/receta/guacamole</loc>
          </url>
        </urlset>
        """
        spider = SitemapSpider(domain="example.com")
        urls = spider.parse_sitemap_urls(xml)
        self.assertEqual(len(urls), 2)
        self.assertIn("https://example.com/receta/tacos", urls)
        self.assertIn("https://example.com/receta/guacamole", urls)

    @mock.patch("marlinspike.spiders.sitemap_spider.SitemapSpider.fetch_sitemap_xml")
    @mock.patch("marlinspike.spiders.base_spider.BaseSpider.fetch_page")
    def test_sitemap_spider_crawl(self, mock_fetch_page, mock_fetch_xml):
        xml = """
        <urlset>
          <loc>https://example.com/receta/paella</loc>
        </urlset>
        """
        html = """
        <html>
        <head>
        <script type="application/ld+json">
        {
          "@type": "Recipe",
          "name": "Paella Valenciana",
          "inLanguage": "es",
          "recipeIngredient": ["Arroz", "Pollo"]
        }
        </script>
        </head>
        </html>
        """
        mock_fetch_xml.return_value = xml
        mock_fetch_page.return_value = html

        spider = SitemapSpider(domain="example.com", delay_seconds=0.0, max_pages=5)
        notes = spider.crawl()

        self.assertEqual(len(notes), 1)
        note = notes[0]
        self.assertEqual(note.title, "Paella Valenciana")
        self.assertIn("lang:es", note.tags)
        self.assertEqual(note.properties["language"].value, "es")


if __name__ == "__main__":
    unittest.main()
