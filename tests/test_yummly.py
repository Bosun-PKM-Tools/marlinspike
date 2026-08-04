import unittest
import json
import pytest
from marlinspike.parsers.yummly import parse_yummly_recipe, format_iso8601_duration

class TestYummlyParser(unittest.TestCase):
    
    def test_duration_formatting(self):
        self.assertEqual(format_iso8601_duration(900), "PT15M")
        self.assertEqual(format_iso8601_duration(3600), "PT1H")
        self.assertEqual(format_iso8601_duration(5400), "PT1H30M")
        self.assertEqual(format_iso8601_duration("45 mins"), "PT45M")
        self.assertEqual(format_iso8601_duration("1.5 hours"), "PT1H30M")
        self.assertEqual(format_iso8601_duration("PT1H45M"), "PT1H45M")
        self.assertIsNone(format_iso8601_duration(None))

    def test_full_recipe_parsing(self):
        recipe_json = {
            "name": "Chocolate Chip Cookies",
            "yield": "24 cookies",
            "prepTimeInSeconds": 900,
            "cookTimeInSeconds": 600,
            "totalTimeInSeconds": 1500,
            "cuisine": "American",
            "category": "Dessert",
            "ingredientLines": [
                "2 cups flour",
                "1 cup chocolate chips",
                "1/2 cup sugar"
            ],
            "instructions": [
                "Preheat oven to 350F.",
                "Mix ingredients in a bowl.",
                "Bake for 10 minutes."
            ],
            "nutritionEstimates": [
                {
                    "attribute": "ENERC_KCAL",
                    "value": 150.5,
                    "unit": {"name": "calorie"}
                }
            ]
        }
        
        md = parse_yummly_recipe(recipe_json)
        
        # Verify Frontmatter
        self.assertIn("recipe_yield: 24 cookies", md)
        self.assertIn("prep_time: PT15M", md)
        self.assertIn("cook_time: PT10M", md)
        self.assertIn("total_time: PT25M", md)
        self.assertIn("recipe_cuisine: American", md)
        self.assertIn("recipe_category: Dessert", md)
        self.assertIn("calories: 150 calories", md)
        
        # Verify Markdown body
        self.assertIn("# Chocolate Chip Cookies", md)
        self.assertIn("- 2 cups flour", md)
        self.assertIn("1. Preheat oven to 350F.", md)
        
        # Verify JSON-LD block
        self.assertIn('<script type="application/ld+json">', md)
        self.assertIn('</script>', md)
        self.assertIn('"@type": "Recipe"', md)
        self.assertIn('"recipeIngredient": [', md)

    def test_malformed_json_string_raises_clear_value_error(self):
        with pytest.raises(ValueError, match="[Ii]nvalid JSON"):
            parse_yummly_recipe('{"name": "Truncat')

    def test_non_object_json_raises_clear_value_error(self):
        with pytest.raises(ValueError, match="JSON object"):
            parse_yummly_recipe('["not", "an", "object"]')
