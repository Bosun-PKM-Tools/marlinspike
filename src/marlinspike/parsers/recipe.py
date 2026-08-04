"""Parser for standard Schema.org and text-based recipes, producing canonical Markdown."""

from __future__ import annotations

import json
from typing import Any, Dict, List
from marlinspike.parsers.yummly import format_iso8601_duration, extract_instructions, extract_ingredients, extract_calories


def parse_recipe_json(content: str | dict[str, Any]) -> str:
    """Parses a Schema.org/Recipe JSON or Yummly JSON into clean Markdown.

    Includes YAML frontmatter, standard Markdown representation, and embedded JSON-LD.
    """
    if isinstance(content, str):
        try:
            data = json.loads(content)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in recipe: {exc}") from exc
    else:
        data = content

    if not isinstance(data, dict):
        raise ValueError(f"Recipe must be a JSON object, got {type(data).__name__}")

    # Extract fields with schema.org / Yummly fallbacks
    name = data.get("name") or data.get("title") or "Unnamed Recipe"
    servings = data.get("recipeYield") or data.get("numberOfServings") or data.get("yield") or data.get("servings")
    
    # Times
    prep_time_raw = data.get("prepTime") or data.get("prepTimeInSeconds")
    cook_time_raw = data.get("cookTime") or data.get("cookTimeInSeconds")
    total_time_raw = data.get("totalTime") or data.get("totalTimeInSeconds")
    
    prep_time = format_iso8601_duration(prep_time_raw)
    cook_time = format_iso8601_duration(cook_time_raw)
    total_time = format_iso8601_duration(total_time_raw)
    
    cuisine = data.get("recipeCuisine") or data.get("cuisine")
    category = data.get("recipeCategory") or data.get("category") or data.get("course")
    
    ingredients = extract_ingredients(data)
    instructions = extract_instructions(data)
    calories = extract_calories(data)

    # Build Frontmatter
    frontmatter = []
    frontmatter.append("---")
    frontmatter.append(f"title: {json.dumps(name) if ':' in name or ',' in name else name}")
    frontmatter.append("type: recipe")
    if servings:
        frontmatter.append(f"recipe_yield: {servings}")
    if prep_time:
        frontmatter.append(f"prep_time: {prep_time}")
    if cook_time:
        frontmatter.append(f"cook_time: {cook_time}")
    if total_time:
        frontmatter.append(f"total_time: {total_time}")
    if cuisine:
        frontmatter.append(f"recipe_cuisine: {cuisine}")
    if category:
        frontmatter.append(f"recipe_category: {category}")
    if calories:
        frontmatter.append(f"calories: {calories}")
    frontmatter.append("---")
    frontmatter_str = "\n".join(frontmatter)

    # Build JSON-LD
    json_ld: Dict[str, Any] = {
        "@context": "https://schema.org",
        "@type": "Recipe",
        "name": name
    }
    if servings:
        json_ld["recipeYield"] = str(servings)
    if prep_time:
        json_ld["prepTime"] = prep_time
    if cook_time:
        json_ld["cookTime"] = cook_time
    if total_time:
        json_ld["totalTime"] = total_time
    if cuisine:
        json_ld["recipeCuisine"] = cuisine
    if category:
        json_ld["recipeCategory"] = category
    if ingredients:
        json_ld["recipeIngredient"] = ingredients
    if instructions:
        json_ld["recipeInstructions"] = [
            {"@type": "HowToStep", "text": step} for step in instructions
        ]
    if calories:
        json_ld["nutrition"] = {
            "@type": "NutritionInformation",
            "calories": calories
        }
        
    json_ld_str = json.dumps(json_ld, indent=2)

    # Build Markdown Body
    body_parts = []
    body_parts.append(f"# {name}\n")
    
    # Metadata Block
    meta = []
    if servings:
        meta.append(f"**Servings:** {servings}")
    if prep_time_raw:
        meta.append(f"**Prep Time:** {prep_time_raw}")
    if cook_time_raw:
        meta.append(f"**Cook Time:** {cook_time_raw}")
    if total_time_raw:
        meta.append(f"**Total Time:** {total_time_raw}")
    if cuisine:
        meta.append(f"**Cuisine:** {cuisine}")
    if category:
        meta.append(f"**Category:** {category}")
    if calories:
        meta.append(f"**Calories:** {calories}")
        
    if meta:
        body_parts.append(" | ".join(meta))
        body_parts.append("")

    if ingredients:
        body_parts.append("## Ingredients")
        for ing in ingredients:
            body_parts.append(f"- {ing}")
        body_parts.append("")
        
    if instructions:
        body_parts.append("## Instructions")
        for i, step in enumerate(instructions, 1):
            body_parts.append(f"{i}. {step}")
        body_parts.append("")

    # Embed JSON-LD script at the bottom of the Markdown file
    body_parts.append("## Schema.org/Recipe Metadata (JSON-LD)")
    body_parts.append('<script type="application/ld+json">')
    body_parts.append(json_ld_str)
    body_parts.append('</script>')

    body_str = "\n".join(body_parts)
    return f"{frontmatter_str}\n\n{body_str}"
