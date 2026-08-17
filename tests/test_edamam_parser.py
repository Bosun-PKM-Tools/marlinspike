import unittest
from marlinspike.parsers.menu import parse_edamam_recipe_payload


class TestEdamamParser(unittest.TestCase):
    def test_parse_edamam_recipe_payload(self):
        payload = {
            "recipe": {
                "label": "Chicken Tikka Masala",
                "url": "https://example.com/recipes/tikka-masala",
                "image": "https://cdn.edamam.com/images/tikka.jpg",
                "yield": 4.0,
                "cuisineType": ["indian"],
                "mealType": ["lunch/dinner"],
                "dishType": ["main course"],
                "dietLabels": ["Low-Carb"],
                "healthLabels": ["Gluten-Free", "Peanut-Free"],
                "ingredientLines": [
                    "500g chicken breast",
                    "1 cup yogurt",
                    "2 tbsp garam masala",
                ],
                "totalNutrients": {
                    "ENERC_KCAL": {"label": "Energy", "quantity": 450.5, "unit": "kcal"},
                    "PROCNT": {"label": "Protein", "quantity": 42.0, "unit": "g"},
                    "FAT": {"label": "Fat", "quantity": 18.2, "unit": "g"},
                },
            }
        }

        note = parse_edamam_recipe_payload(payload)
        self.assertEqual(note.title, "Chicken Tikka Masala")
        self.assertIn("# Chicken Tikka Masala", note.body)
        self.assertIn("- **Cuisine**: indian", note.body)
        self.assertIn("## Nutrition Facts", note.body)
        self.assertIn("Energy | 450.5 | kcal", note.body)
        self.assertIn("diet:low-carb", note.tags)
        self.assertIn("health:gluten-free", note.tags)
        self.assertEqual(note.properties["image_url"].value, "https://cdn.edamam.com/images/tikka.jpg")


if __name__ == "__main__":
    unittest.main()
