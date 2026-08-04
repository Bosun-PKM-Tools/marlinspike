import json
from pathlib import Path

from marlinspike.adapters.yummly_adapter import parse_yummly_export, parse_yummly_file

FIXTURES = Path(__file__).parent / "fixtures"
SAMPLE_YUMMLY = FIXTURES / "sample-yummly.json"
MALFORMED_YUMMLY = FIXTURES / "sample-yummly-malformed.json"


def _by_title(recipes, title):
    return next(r for r in recipes if r["title"] == title)


class TestYummlyAdapter:
    def test_multiple_recipes_in_one_export(self):
        recipes, errors = parse_yummly_file(SAMPLE_YUMMLY)
        assert errors == []
        assert len(recipes) == 3

    def test_full_recipe_fields(self):
        recipes, _ = parse_yummly_file(SAMPLE_YUMMLY)
        recipe = _by_title(recipes, "Weeknight Chili")
        assert recipe["id"] == "yum-rec-0001"
        assert recipe["source_url"] == "https://example.com/recipes/chili"
        assert recipe["tags"] == ["dinner", "comfort-food"]
        assert recipe["images"] == [
            "https://example.com/images/chili-1.jpg",
            "https://example.com/images/chili-2.jpg",
        ]
        assert recipe["cuisine"] == "American"
        assert recipe["course"] == "Main Course"
        assert recipe["servings"] == 6

    def test_ingredients_parsed_from_free_text_lines(self):
        recipes, _ = parse_yummly_file(SAMPLE_YUMMLY)
        recipe = _by_title(recipes, "Weeknight Chili")
        beef = next(i for i in recipe["ingredients"] if "beef" in i["name"])
        assert beef["quantity"] == 1
        assert beef["unit"] == "lb"
        assert beef["name"] == "ground beef"

    def test_ingredients_parsed_from_structured_dicts(self):
        recipes, _ = parse_yummly_file(SAMPLE_YUMMLY)
        recipe = _by_title(recipes, "Simple Garden Salad")
        lettuce = next(i for i in recipe["ingredients"] if "lettuce" in i["name"])
        assert lettuce["quantity"] == 1
        assert lettuce["unit"] == "head"

    def test_steps_from_string_array(self):
        recipes, _ = parse_yummly_file(SAMPLE_YUMMLY)
        recipe = _by_title(recipes, "Weeknight Chili")
        assert recipe["steps"][0] == "Brown the beef in a large pot."
        assert len(recipe["steps"]) == 3

    def test_steps_from_newline_separated_string(self):
        recipes, _ = parse_yummly_file(SAMPLE_YUMMLY)
        recipe = _by_title(recipes, "Untitled Draft Recipe")
        assert recipe["steps"] == ["Mix everything together.", "Serve immediately."]

    def test_time_conversion_from_seconds(self):
        recipes, _ = parse_yummly_file(SAMPLE_YUMMLY)
        recipe = _by_title(recipes, "Weeknight Chili")
        assert recipe["prep_time_minutes"] == 15
        assert recipe["cook_time_minutes"] == 30

    def test_time_conversion_from_duration_strings(self):
        recipes, _ = parse_yummly_file(SAMPLE_YUMMLY)
        recipe = _by_title(recipes, "Simple Garden Salad")
        assert recipe["prep_time_minutes"] == 10
        assert recipe["cook_time_minutes"] == 0

    def test_missing_optional_fields_default_gracefully(self):
        recipes, _ = parse_yummly_file(SAMPLE_YUMMLY)
        recipe = _by_title(recipes, "Untitled Draft Recipe")
        assert recipe["source_url"] is None
        assert recipe["tags"] == []
        assert recipe["images"] == []
        assert recipe["nutrition"] is None
        assert recipe["servings"] is None
        assert recipe["cuisine"] is None
        assert recipe["ingredients"] == []

    def test_nutrition_extracted_when_present(self):
        recipes, _ = parse_yummly_file(SAMPLE_YUMMLY)
        recipe = _by_title(recipes, "Weeknight Chili")
        assert recipe["nutrition"] is not None
        assert recipe["nutrition"].get("calories") == 420

    def test_malformed_entry_missing_id_gets_generated_id(self):
        recipes, errors = parse_yummly_file(SAMPLE_YUMMLY)
        assert errors == []
        recipe = _by_title(recipes, "Untitled Draft Recipe")
        assert recipe["id"]

    def test_parse_yummly_export_accepts_json_string(self):
        raw = SAMPLE_YUMMLY.read_text(encoding="utf-8")
        recipes, errors = parse_yummly_export(raw)
        assert errors == []
        assert len(recipes) == 3

    def test_parse_yummly_export_accepts_python_list(self):
        data = json.loads(SAMPLE_YUMMLY.read_text(encoding="utf-8"))
        recipes, errors = parse_yummly_export(data)
        assert errors == []
        assert len(recipes) == 3

    def test_non_list_entry_is_skipped_with_error(self):
        recipes, errors = parse_yummly_export([{"name": "Ok Recipe"}, "not-a-recipe-object"])
        assert len(recipes) == 1
        assert len(errors) == 1


class TestYummlyAdapterMalformedTopLevelJson:
    def test_truncated_json_string_returns_empty_with_error_not_crash(self):
        recipes, errors = parse_yummly_export('[{"name": "Ok"}, {"name": "Truncat')
        assert recipes == []
        assert len(errors) == 1

    def test_garbage_string_returns_empty_with_error_not_crash(self):
        recipes, errors = parse_yummly_export("not json at all")
        assert recipes == []
        assert len(errors) == 1

    def test_truncated_file_returns_empty_with_error_not_crash(self):
        recipes, errors = parse_yummly_file(MALFORMED_YUMMLY)
        assert recipes == []
        assert len(errors) == 1
