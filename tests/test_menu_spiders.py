import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from marlinspike.parsers.menu import parse_menu_html, parse_schema_ld_json, parse_heuristic_html_menu
from marlinspike.parsers.ocr_menu import parse_menu_image_text
from marlinspike.spiders.generic_spider import GenericMenuSpider


class MenuSpidersAndParsersTests(unittest.TestCase):
    def test_parse_schema_ld_json_recipe(self):
        html = """
        <html>
        <head>
        <script type="application/ld+json">
        {
          "@context": "https://schema.org/",
          "@type": "Recipe",
          "name": "Guacamole Dip",
          "description": "Fresh house guacamole",
          "recipeIngredient": ["2 avocados", "1/2 tsp salt", "1 tbsp lime juice"],
          "recipeInstructions": ["Mash avocados.", "Mix ingredients.", "Serve with chips."],
          "prepTime": "PT10M"
        }
        </script>
        </head>
        <body></body>
        </html>
        """
        notes = parse_schema_ld_json(html, source_url="https://example.com/guacamole")
        self.assertEqual(len(notes), 1)
        note = notes[0]
        self.assertEqual(note.title, "Guacamole Dip")
        self.assertEqual(note.type, "recipe")
        self.assertIn("2 avocados", note.body)
        self.assertIn("Mash avocados.", note.body)

    def test_parse_schema_ld_json_howto_sections(self):
        html = """
        <html>
        <head>
        <script type="application/ld+json">
        {
          "@type": "Recipe",
          "name": "Composite Pasta",
          "recipeInstructions": [
            {
              "@type": "HowToSection",
              "name": "For the Sauce",
              "itemListElement": [
                { "@type": "HowToStep", "text": "Melt butter in pan." },
                { "@type": "HowToStep", "text": "Add heavy cream and parmesan." }
              ]
            }
          ]
        }
        </script>
        </head>
        </html>
        """
        notes = parse_schema_ld_json(html, source_url="https://example.com/pasta")
        self.assertEqual(len(notes), 1)
        note = notes[0]
        self.assertIn("**For the Sauce**", note.body)
        self.assertIn("Melt butter in pan.", note.body)
        self.assertIn("Add heavy cream and parmesan.", note.body)

    def test_parse_schema_ld_json_menu(self):
        html = """
        <html>
        <head>
        <script type="application/ld+json">
        {
          "@type": "Menu",
          "name": "Dinner Menu",
          "hasMenuSection": [
            {
              "@type": "MenuSection",
              "name": "Appetizers",
              "hasMenuItem": [
                {
                  "@type": "MenuItem",
                  "name": "Truffle Fries",
                  "description": "Hand-cut fries with truffle oil",
                  "offers": { "price": "12.00" }
                }
              ]
            }
          ]
        }
        </script>
        </head>
        </html>
        """
        notes = parse_menu_html(html, source_url="https://example.com/menu")
        self.assertEqual(len(notes), 1)
        note = notes[0]
        self.assertEqual(note.title, "Menu: Dinner Menu")
        self.assertIn("Truffle Fries", note.body)
        self.assertIn("$12.00", note.body)

    def test_parse_heuristic_html_menu(self):
        html = """
        <html>
        <body>
          <h2>STARTERS</h2>
          <div>Crispy Calamari $15.50</div>
          <div>Served with spicy marinara sauce</div>
          <div>Garlic Bread $8.00</div>
          <div>Toasted sourdough with garlic butter</div>
        </body>
        </html>
        """
        notes = parse_heuristic_html_menu(html, source_url="https://example.com/food")
        self.assertEqual(len(notes), 1)
        note = notes[0]
        self.assertIn("Crispy Calamari", note.body)
        self.assertIn("$15.50", note.body)

    def test_parse_ocr_menu(self):
        raw_ocr_text = """
        STARTERS
        Bruschetta $10.50
        Toasted bread with fresh tomatoes and basil
        
        MAINS
        Grilled Salmon $26.00
        Wild caught salmon with lemon butter sauce
        """
        notes = parse_menu_image_text(raw_ocr_text, filename="menu_scan.png")
        self.assertEqual(len(notes), 1)
        note = notes[0]
        self.assertEqual(note.title, "OCR Menu: menu_scan.png")
        self.assertIn("Bruschetta", note.body)
        self.assertIn("$10.50", note.body)
        self.assertIn("Grilled Salmon", note.body)

    @mock.patch("marlinspike.spiders.base_spider.BaseSpider.fetch_page")
    def test_generic_spider_crawling(self, mock_fetch):
        page1 = """
        <html><body>
          <a href="/recipes/tacos">Tacos</a>
          <script type="application/ld+json">
          {"@type": "Recipe", "name": "Salsa", "recipeIngredient": ["Tomatoes"]}
          </script>
        </body></html>
        """
        page2 = """
        <html><body>
          <script type="application/ld+json">
          {"@type": "Recipe", "name": "Tacos", "recipeIngredient": ["Tortilla", "Beef"]}
          </script>
        </body></html>
        """
        mock_fetch.side_effect = [page1, page2]

        spider = GenericMenuSpider(
            domain="example.com",
            start_urls=["https://example.com/index"],
            delay_seconds=0.0,
            max_pages=5,
        )
        notes = spider.crawl()

        self.assertEqual(len(notes), 2)
        titles = {n.title for n in notes}
        self.assertIn("Salsa", titles)
        self.assertIn("Tacos", titles)


if __name__ == "__main__":
    unittest.main()
