import json
import re
from typing import Dict, Any, Union, List

def format_iso8601_duration(seconds_or_str: Union[int, float, str, None]) -> Union[str, None]:
    """
    Converts numeric seconds or duration strings (like '45 mins') to ISO 8601 duration formats (e.g. 'PT45M').
    """
    if not seconds_or_str:
        return None
    if isinstance(seconds_or_str, (int, float)):
        seconds = int(seconds_or_str)
        hours = seconds // 3600
        minutes = (seconds % 3600) // 60
        secs = seconds % 60
        parts = []
        if hours > 0:
            parts.append(f"{hours}H")
        if minutes > 0 or (hours > 0 and secs > 0):
            parts.append(f"{minutes}M")
        if secs > 0 or not parts:
            parts.append(f"{secs}S")
        return "PT" + "".join(parts)
    
    s = str(seconds_or_str).strip()
    if s.startswith("PT"):
        return s
        
    # Match strings like "45 mins" or "1.5 hours"
    m = re.findall(r'(\d+(?:\.\d+)?)\s*(h|m|s|hour|min|sec|second)', s, re.I)
    if m:
        hours = 0.0
        minutes = 0.0
        secs = 0.0
        for val, unit in m:
            val = float(val)
            unit = unit.lower()
            if 'h' in unit:
                hours += val
            elif 'm' in unit:
                minutes += val
            elif 's' in unit or 'sec' in unit:
                secs += val
        total_seconds = int(hours * 3600 + minutes * 60 + secs)
        return format_iso8601_duration(total_seconds)
    return s

def extract_instructions(data: Dict[str, Any]) -> List[str]:
    raw = data.get("recipeInstructions") or data.get("instructions") or data.get("steps") or []
    if isinstance(raw, str):
        return [line.strip() for line in raw.split("\n") if line.strip()]
    
    steps = []
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, str):
                steps.append(item.strip())
            elif isinstance(item, dict):
                text_val = item.get("text") or item.get("description")
                if text_val:
                    steps.append(str(text_val).strip())
    return steps

def extract_ingredients(data: Dict[str, Any]) -> List[str]:
    raw = data.get("recipeIngredient") or data.get("ingredientLines") or data.get("ingredients") or []
    if isinstance(raw, str):
        return [line.strip() for line in raw.split("\n") if line.strip()]
    if isinstance(raw, list):
        res = []
        for item in raw:
            if isinstance(item, str):
                res.append(item.strip())
            elif isinstance(item, dict):
                name = item.get("name") or item.get("text")
                if name:
                    amount = item.get("amount", "")
                    unit = item.get("unit", "")
                    if amount or unit:
                        res.append(f"{amount} {unit} {name}".strip())
                    else:
                        res.append(name.strip())
        return res
    return []

def extract_calories(data: Dict[str, Any]) -> Union[str, None]:
    cal = data.get("calories")
    if cal:
        return str(cal)
        
    nut = data.get("nutrition")
    if isinstance(nut, dict):
        cal = nut.get("calories")
        if cal:
            return str(cal)
            
    estimates = data.get("nutritionEstimates")
    if isinstance(estimates, list):
        for est in estimates:
            if isinstance(est, dict):
                attr = est.get("attribute", "")
                if attr == "ENERC_KCAL":
                    val = est.get("value")
                    if val is not None:
                        return f"{int(val)} calories"
                desc = est.get("description", "").lower()
                if "calories" in desc:
                    val = est.get("value")
                    if val is not None:
                        return f"{int(val)} calories"
    return None

def parse_yummly_recipe(content: Union[str, Dict[str, Any]]) -> str:
    """
    Parses a .yummly recipe JSON file into clean Markdown styled as Schema.org/Recipe.
    Includes YAML frontmatter, standard Markdown representation, and embedded JSON-LD.
    """
    if isinstance(content, str):
        try:
            data = json.loads(content)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in Yummly recipe: {exc}") from exc
    else:
        data = content

    if not isinstance(data, dict):
        raise ValueError(f"Yummly recipe must be a JSON object, got {type(data).__name__}")

    name = data.get("name") or data.get("title") or "Unnamed Recipe"
    servings = data.get("numberOfServings") or data.get("yield") or data.get("servings")
    
    # Times
    prep_time_raw = data.get("prepTime") or data.get("prepTimeInSeconds")
    cook_time_raw = data.get("cookTime") or data.get("cookTimeInSeconds")
    total_time_raw = data.get("totalTime") or data.get("totalTimeInSeconds")
    
    prep_time = format_iso8601_duration(prep_time_raw)
    cook_time = format_iso8601_duration(cook_time_raw)
    total_time = format_iso8601_duration(total_time_raw)
    
    cuisine = data.get("recipeCuisine") or data.get("cuisine")
    category = data.get("recipeCategory") or data.get("category")
    
    ingredients = extract_ingredients(data)
    instructions = extract_instructions(data)
    calories = extract_calories(data)

    # Build Frontmatter (Schema.org compliant tags)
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

    # Build JSON-LD (Schema.org/Recipe)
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
