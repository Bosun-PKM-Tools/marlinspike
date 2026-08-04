import json
import tempfile
import unittest
from pathlib import Path

from marlinspike.adapters import recipe_import_adapter
from marlinspike.detect import detect_source


class TestRecipeImportAdapter(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.dir_path = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_single_recipe_import(self):
        recipe_path = self.dir_path / "recipe1.json"
        recipe_path.write_text(json.dumps({
            "name": "Skillet Beans",
            "recipeIngredient": ["1 cup beans", "1 tsp salt"],
            "recipeInstructions": ["Warm beans in skillet.", "Enjoy!"],
            "prepTime": "PT5M",
            "cookTime": "PT10M",
            "recipeYield": "2 servings"
        }), encoding="utf-8")

        # Verify detection
        det = detect_source(str(recipe_path))
        self.assertEqual(det.kind, "recipe")
        self.assertEqual(det.registry_key, "recipe")

        # Parse via adapter
        notes = recipe_import_adapter({"path": str(recipe_path)})
        self.assertEqual(len(notes), 1)
        note = notes[0]

        self.assertEqual(note.title, "Skillet Beans")
        self.assertEqual(note.source_system, "recipe")
        self.assertIn("1 cup beans", note.body)
        self.assertIn("Warm beans in skillet.", note.body)
        self.assertIn("PT5M", note.body)

    def test_multiple_recipes_directory(self):
        (self.dir_path / "recipe1.json").write_text(json.dumps({
            "name": "Recipe A",
            "recipeIngredient": ["ingredient a"],
            "recipeInstructions": ["step a"]
        }), encoding="utf-8")
        (self.dir_path / "recipe2.json").write_text(json.dumps({
            "name": "Recipe B",
            "recipeIngredient": ["ingredient b"],
            "recipeInstructions": ["step b"]
        }), encoding="utf-8")

        notes = recipe_import_adapter({"path": str(self.dir_path)})
        self.assertEqual(len(notes), 2)
        titles = {n.title for n in notes}
        self.assertEqual(titles, {"Recipe A", "Recipe B"})


if __name__ == "__main__":
    unittest.main()
