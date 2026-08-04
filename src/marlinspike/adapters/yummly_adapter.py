"""
Yummly recipe export ingest adapter.

Yummly's personal-export JSON format is not publicly documented and no sample
was available at implementation time, so this adapter targets an **assumed
schema** inferred from Yummly's public recipe API/site conventions (also
echoed by marlinspike.parsers.yummly, which targets the same rough shape but
renders Markdown instead of structured JSON). The assumed schema is a JSON
array of recipe objects with (any subset of) these fields:

    name | title                        -> title
    ingredientLines | recipeIngredient | ingredients (str[] or dict[])
    recipeInstructions | instructions | steps (str[], dict[] with "text", or
        a single newline-separated string)
    tags (str[])
    source | sourceUrl | url            -> source_url
    images (str[])
    nutritionEstimates (list of {attribute, value, unit}) | nutrition (dict)
    prepTimeInSeconds | prepTime        -> prep_time_minutes
    cookTimeInSeconds | cookTime        -> cook_time_minutes
    numberOfServings | yield | servings -> servings
    recipeCuisine | cuisine             -> cuisine
    recipeCategory | course             -> course

See tests/fixtures/sample-yummly.json for a synthetic export matching this
assumed schema.

Each adapter output dict matches:

    {
        "id", "title", "ingredients": [{"name", "quantity", "unit"}],
        "steps": [...], "tags", "source_url", "images", "nutrition",
        "cook_time_minutes", "prep_time_minutes", "servings", "cuisine",
        "course",
    }

A malformed entry (not an object, or unusable) is skipped and logged rather
than aborting the whole batch.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from pathlib import Path
from typing import Any, Optional, Union

logger = logging.getLogger("marlinspike.adapters.yummly_adapter")

_UNITS = {
    "cup", "cups", "tbsp", "tablespoon", "tablespoons", "tsp", "teaspoon",
    "teaspoons", "oz", "ounce", "ounces", "lb", "lbs", "pound", "pounds",
    "g", "gram", "grams", "kg", "ml", "l", "liter", "liters", "can", "cans",
    "head", "heads", "clove", "cloves", "pinch", "dash", "quart", "quarts",
    "pint", "pints", "gallon", "gallons", "slice", "slices",
}

_QUANTITY_RE = re.compile(r"^\s*(\d+(?:[./]\d+)?)\s+(.*)$")


def _parse_ingredient_line(line: str) -> dict:
    line = line.strip()
    match = _QUANTITY_RE.match(line)
    if not match:
        return {"name": line, "quantity": None, "unit": None}

    quantity_raw, rest = match.groups()
    quantity: Union[int, float] = (
        int(quantity_raw) if quantity_raw.isdigit() else float(quantity_raw)
        if "." in quantity_raw else quantity_raw
    )

    rest_tokens = rest.split(None, 1)
    if rest_tokens and rest_tokens[0].lower().rstrip("s") + "s" in _UNITS \
            or (rest_tokens and rest_tokens[0].lower() in _UNITS):
        unit = rest_tokens[0]
        name = rest_tokens[1] if len(rest_tokens) > 1 else ""
    else:
        unit = None
        name = rest

    return {"name": name.strip(), "quantity": quantity, "unit": unit}


def _extract_ingredients(data: dict) -> list[dict]:
    raw = data.get("recipeIngredient") or data.get("ingredientLines") or data.get("ingredients") or []
    if isinstance(raw, str):
        raw = [line for line in raw.split("\n") if line.strip()]

    result = []
    for item in raw:
        if isinstance(item, str):
            result.append(_parse_ingredient_line(item))
        elif isinstance(item, dict):
            name = item.get("name") or item.get("text") or item.get("ingredient") or ""
            result.append({
                "name": str(name).strip(),
                "quantity": item.get("quantity", item.get("amount")),
                "unit": item.get("unit"),
            })
    return result


def _extract_steps(data: dict) -> list[str]:
    raw = data.get("recipeInstructions") or data.get("instructions") or data.get("steps") or []
    if isinstance(raw, str):
        return [line.strip() for line in raw.split("\n") if line.strip()]

    steps = []
    for item in raw:
        if isinstance(item, str):
            steps.append(item.strip())
        elif isinstance(item, dict):
            text = item.get("text") or item.get("description")
            if text:
                steps.append(str(text).strip())
    return steps


def _duration_to_minutes(raw: Any) -> Optional[int]:
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return int(raw) // 60
    s = str(raw).strip()
    if s.upper().startswith("PT"):
        hours = re.search(r"(\d+)H", s.upper())
        minutes = re.search(r"(\d+)M", s.upper())
        total = (int(hours.group(1)) * 60 if hours else 0) + (int(minutes.group(1)) if minutes else 0)
        return total
    matches = re.findall(r"(\d+(?:\.\d+)?)\s*(h|hour|hours|m|min|mins|minute|minutes)", s, re.I)
    if matches:
        total = 0.0
        for value, unit in matches:
            total += float(value) * (60 if unit.lower().startswith("h") else 1)
        return int(total)
    if s.isdigit():
        return int(s)
    return None


def _extract_servings(data: dict) -> Optional[int]:
    raw = data.get("numberOfServings") or data.get("yield") or data.get("servings")
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return int(raw)
    match = re.search(r"\d+", str(raw))
    return int(match.group()) if match else None


def _extract_nutrition(data: dict) -> Optional[dict]:
    if isinstance(data.get("nutrition"), dict):
        return data["nutrition"]

    estimates = data.get("nutritionEstimates")
    if not isinstance(estimates, list):
        return None

    nutrition: dict[str, Any] = {}
    for est in estimates:
        if not isinstance(est, dict):
            continue
        value = est.get("value")
        if value is None:
            continue
        if est.get("attribute") == "ENERC_KCAL":
            nutrition["calories"] = value
        elif est.get("attribute") == "PROCNT":
            nutrition["protein_grams"] = value
    return nutrition or None


def _parse_recipe(data: dict) -> dict:
    title = data.get("name") or data.get("title") or "Untitled Recipe"
    source_url = data.get("source") or data.get("sourceUrl") or data.get("url")
    recipe_id = data.get("id") or hashlib.md5(f"{title}{source_url or ''}".encode("utf-8")).hexdigest()

    return {
        "id": str(recipe_id),
        "title": title,
        "ingredients": _extract_ingredients(data),
        "steps": _extract_steps(data),
        "tags": data.get("tags", []) or [],
        "source_url": source_url,
        "images": data.get("images", []) or [],
        "nutrition": _extract_nutrition(data),
        "cook_time_minutes": _duration_to_minutes(data.get("cookTime") or data.get("cookTimeInSeconds")),
        "prep_time_minutes": _duration_to_minutes(data.get("prepTime") or data.get("prepTimeInSeconds")),
        "servings": _extract_servings(data),
        "cuisine": data.get("recipeCuisine") or data.get("cuisine"),
        "course": data.get("recipeCategory") or data.get("course"),
    }


def parse_yummly_export(content: Union[str, list, dict]) -> tuple[list[dict], list[str]]:
    """Parse a Yummly export (JSON string, list of dicts, or single dict) into
    (recipes, error_messages). Malformed entries are skipped, not fatal --
    including a completely invalid/truncated top-level JSON string, which
    returns an empty result plus a single error rather than raising."""
    if isinstance(content, str):
        try:
            data = json.loads(content)
        except json.JSONDecodeError as exc:
            message = f"Failed to parse Yummly export: invalid top-level JSON: {exc}"
            logger.error(message)
            return [], [message]
    else:
        data = content

    rows = data if isinstance(data, list) else [data]

    recipes: list[dict] = []
    errors: list[str] = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            message = f"Skipped malformed Yummly entry at index {index}: not a JSON object"
            logger.error(message)
            errors.append(message)
            continue
        try:
            recipes.append(_parse_recipe(row))
        except (KeyError, TypeError, ValueError) as exc:
            message = f"Skipped malformed Yummly entry at index {index}: {exc}"
            logger.error(message)
            errors.append(message)

    return recipes, errors


def parse_yummly_file(path: Path | str) -> tuple[list[dict], list[str]]:
    """Parse a Yummly export JSON file into (recipes, error_messages)."""
    path = Path(path)
    return parse_yummly_export(path.read_text(encoding="utf-8"))
