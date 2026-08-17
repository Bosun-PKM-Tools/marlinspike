"""Tier 1 (Schema.org/JSON-LD) and Tier 2 (Heuristic HTML) Menu & Recipe Parser."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from marlinspike.canonical.models import CanonicalProperty, CanonicalNote


def _clean_text(text: str) -> str:
    if not text:
        return ""
    # Strip HTML tags if any remain
    cleaned = re.sub(r"<[^>]+>", " ", str(text))
    return re.sub(r"\s+", " ", cleaned).strip()


def _extract_instruction_steps(raw_instructions: Any) -> List[str]:
    steps: List[str] = []
    if isinstance(raw_instructions, str):
        cleaned = _clean_text(raw_instructions)
        if cleaned:
            steps.append(cleaned)
    elif isinstance(raw_instructions, list):
        for item in raw_instructions:
            steps.extend(_extract_instruction_steps(item))
    elif isinstance(raw_instructions, dict):
        item_type = str(raw_instructions.get("@type", ""))
        if "HowToSection" in item_type or "itemListElement" in raw_instructions:
            sec_name = _clean_text(raw_instructions.get("name") or "")
            if sec_name:
                steps.append(f"**{sec_name}**")
            sub_items = raw_instructions.get("itemListElement") or []
            steps.extend(_extract_instruction_steps(sub_items))
        else:
            step_text = _clean_text(raw_instructions.get("text") or raw_instructions.get("name") or "")
            if step_text:
                steps.append(step_text)
    return steps


def parse_schema_ld_json(html_str: str, source_url: str = "") -> List[CanonicalNote]:
    """Tier 1 Parser: Extracts Schema.org/Recipe, Menu, and MenuItem objects from JSON-LD script blocks."""
    notes: List[CanonicalNote] = []

    # Find all <script type="application/ld+json"> blocks
    pattern = re.compile(
        r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        re.DOTALL | re.IGNORECASE,
    )
    matches = pattern.findall(html_str)

    now_iso = datetime.now(timezone.utc).isoformat()
    domain = urlparse(source_url).netloc or "web-intake"

    for block in matches:
        block_cleaned = block.strip()
        if not block_cleaned:
            continue
        try:
            payload = json.loads(block_cleaned)
        except json.JSONDecodeError:
            continue

        # Single item vs @graph list
        items = []
        if isinstance(payload, dict):
            if "@graph" in payload and isinstance(payload["@graph"], list):
                items.extend(payload["@graph"])
            else:
                items.append(payload)
        elif isinstance(payload, list):
            items.extend(payload)

        for item in items:
            if not isinstance(item, dict):
                continue
            item_type = item.get("@type", "")
            if isinstance(item_type, list):
                item_type_str = " ".join([str(t) for t in item_type])
            else:
                item_type_str = str(item_type)

            # 1. Recipe Schema
            if "Recipe" in item_type_str:
                name = _clean_text(item.get("name") or "Untitled Recipe")
                description = _clean_text(item.get("description") or "")

                ingredients = item.get("recipeIngredient") or item.get("ingredients") or []
                if isinstance(ingredients, str):
                    ingredients = [ingredients]

                instruction_steps = _extract_instruction_steps(item.get("recipeInstructions") or [])

                yield_val = _clean_text(item.get("recipeYield") or "")
                prep_time = _clean_text(item.get("prepTime") or "")
                cook_time = _clean_text(item.get("cookTime") or "")

                body_lines = [f"# {name}"]
                if description:
                    body_lines.append(f"\n*{description}*")
                body_lines.append("\n---\n")

                if yield_val or prep_time or cook_time:
                    body_lines.append("## Details")
                    if yield_val:
                        body_lines.append(f"- **Yield:** {yield_val}")
                    if prep_time:
                        body_lines.append(f"- **Prep Time:** {prep_time}")
                    if cook_time:
                        body_lines.append(f"- **Cook Time:** {cook_time}")
                    body_lines.append("")

                if ingredients:
                    body_lines.append("## Ingredients")
                    for ing in ingredients:
                        body_lines.append(f"- {_clean_text(str(ing))}")
                    body_lines.append("")

                if instruction_steps:
                    body_lines.append("## Instructions")
                    for idx, stp in enumerate(instruction_steps, start=1):
                        body_lines.append(f"{idx}. {stp}")
                    body_lines.append("")

                lang_val = _clean_text(item.get("inLanguage") or "en").lower().split("-")[0][:2]

                note_id = f"recipe-{domain}-{re.sub(r'[^a-zA-Z0-9]', '-', name.lower())[:30]}"
                note = CanonicalNote(
                    id=note_id,
                    title=name,
                    body="\n".join(body_lines),
                    created_at=now_iso,
                    updated_at=now_iso,
                    source_system="schema_ld_json",
                    type="recipe",
                    tags=["schema_org", "recipe", domain, f"lang:{lang_val}"],
                )
                note.properties["url"] = CanonicalProperty("url", source_url, "url")
                note.properties["language"] = CanonicalProperty("language", lang_val, "text")
                notes.append(note)

            # 2. Menu or MenuItem Schema
            elif "Menu" in item_type_str or "MenuItem" in item_type_str:
                name = _clean_text(item.get("name") or "Commercial Menu")
                description = _clean_text(item.get("description") or "")
                has_menu_sections = item.get("hasMenuSection") or item.get("hasMenuItem") or []
                if isinstance(has_menu_sections, dict):
                    has_menu_sections = [has_menu_sections]

                body_lines = [f"# Menu: {name}"]
                if description:
                    body_lines.append(f"\n*{description}*")
                body_lines.append("\n---\n")

                for sec in has_menu_sections:
                    if isinstance(sec, dict):
                        sec_name = _clean_text(sec.get("name") or "Menu Section")
                        body_lines.append(f"## {sec_name}")
                        sec_items = sec.get("hasMenuItem") or sec.get("menuItem") or []
                        if isinstance(sec_items, dict):
                            sec_items = [sec_items]
                        for mitem in sec_items:
                            if isinstance(mitem, dict):
                                m_name = _clean_text(mitem.get("name") or "")
                                m_desc = _clean_text(mitem.get("description") or "")
                                price = ""
                                offers = mitem.get("offers")
                                if isinstance(offers, dict):
                                    price = str(offers.get("price") or offers.get("priceSpecification", {}).get("price") or "")
                                elif isinstance(offers, list) and offers:
                                    price = str(offers[0].get("price") or "")
                                price_str = f" (${price})" if price else ""
                                body_lines.append(f"- **{m_name}**{price_str}: {m_desc}")
                        body_lines.append("")

                note_id = f"menu-{domain}-{re.sub(r'[^a-zA-Z0-9]', '-', name.lower())[:30]}"
                note = CanonicalNote(
                    id=note_id,
                    title=f"Menu: {name}",
                    body="\n".join(body_lines),
                    created_at=now_iso,
                    updated_at=now_iso,
                    source_system="schema_ld_json",
                    type="menu",
                    tags=["schema_org", "menu", domain],
                )
                note.properties["url"] = CanonicalProperty("url", source_url, "url")
                notes.append(note)

    return notes


def parse_heuristic_html_menu(html_str: str, source_url: str = "") -> List[CanonicalNote]:
    """Tier 2 Parser: Extracts restaurant menu items and prices using HTML structural patterns."""
    notes: List[CanonicalNote] = []
    now_iso = datetime.now(timezone.utc).isoformat()
    domain = urlparse(source_url).netloc or "web-intake"

    # Match price patterns like $14.50, 14.50$, $12, 12€, etc.
    price_pattern = re.compile(r"(\$|€|£)?\s*(\d{1,3}(?:\.\d{2})?)\s*(\$|€|£)?")

    # Look for menu item block patterns: heading/item name followed by price and description
    lines = [line.strip() for line in html_str.splitlines() if line.strip()]
    
    extracted_items = []
    current_section = "Menu Items"

    for i, line in enumerate(lines):
        clean_line = _clean_text(line)
        # Check if line looks like a Section Header (e.g. <h2>Starters</h2>, APPETIZERS)
        if re.search(r"<(h[1-4]|header)[^>]*>(.*?)</\1>", line, re.IGNORECASE) or (
            clean_line.isupper() and len(clean_line) < 30 and not price_pattern.search(clean_line)
        ):
            current_section = _clean_text(clean_line)
            continue

        # Check for item + price
        match = price_pattern.search(clean_line)
        if match and len(clean_line) < 120:
            price_val = match.group(0).strip()
            item_title = price_pattern.sub("", clean_line).strip(" -:•")
            if item_title and len(item_title) > 2:
                # Look ahead 1 line for description
                desc = ""
                if i + 1 < len(lines):
                    next_line = _clean_text(lines[i + 1])
                    if not price_pattern.search(next_line) and len(next_line) < 200:
                        desc = next_line

                extracted_items.append({
                    "section": current_section,
                    "title": item_title,
                    "price": price_val,
                    "description": desc,
                })

    if not extracted_items:
        return notes

    # Group extracted items into a CanonicalNote Menu
    title = f"Menu - {domain}"
    body_lines = [f"# Restaurant Menu: {domain}", f"Source: {source_url}", "\n---\n"]

    current_sec = ""
    for item in extracted_items:
        if item["section"] != current_sec:
            current_sec = item["section"]
            body_lines.append(f"\n## {current_sec}\n")
        desc_str = f" - *{item['description']}*" if item["description"] else ""
        body_lines.append(f"- **{item['title']}** ({item['price']}){desc_str}")

    note_id = f"heuristic-menu-{domain}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
    note = CanonicalNote(
        id=note_id,
        title=title,
        body="\n".join(body_lines),
        created_at=now_iso,
        updated_at=now_iso,
        source_system="heuristic_html_parser",
        type="menu",
        tags=["heuristic", "menu", domain],
    )
    note.properties["url"] = CanonicalProperty("url", source_url, "url")
    notes.append(note)

    return notes


def parse_recipe_scrapers_fallback(html_str: str, source_url: str = "") -> List[CanonicalNote]:
    """Tier 2 Parser Fallback: Uses open-source recipe-scrapers library."""
    if not source_url:
        return []
    try:
        from recipe_scrapers import scrape_html
        scraper = scrape_html(html_str, org_url=source_url)
        title = scraper.title()
        ingredients = scraper.ingredients()
        instructions = scraper.instructions().split("\n")
        
        if not title or not ingredients:
            return []

        now_iso = datetime.now(timezone.utc).isoformat()
        domain = urlparse(source_url).netloc or "web-intake"

        body_lines = [f"# {title}", f"Source: {source_url}\n", "## Ingredients"]
        for ing in ingredients:
            body_lines.append(f"- {ing}")
        body_lines.append("\n## Instructions")
        for i, step in enumerate(instructions, 1):
            if step.strip():
                body_lines.append(f"{i}. {step.strip()}")

        note_id = f"recipe-scraper-{domain}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
        note = CanonicalNote(
            id=note_id,
            title=title,
            body="\n".join(body_lines),
            created_at=now_iso,
            updated_at=now_iso,
            source_system="recipe_scrapers_fallback",
            type="recipe",
            tags=["recipe_scrapers", "recipe", domain],
        )
        note.properties["url"] = CanonicalProperty("url", source_url, "url")
        return [note]
    except Exception:
        return []


def parse_menu_html(html_str: str, source_url: str = "") -> List[CanonicalNote]:
    """Combined Multi-Tier HTML Parser for Web Recipes and Commercial Menus."""
    # 1. Tier 1: Try Schema.org JSON-LD structured extraction first
    schema_notes = parse_schema_ld_json(html_str, source_url)
    if schema_notes:
        return schema_notes

    # 2. Tier 2: Try recipe-scrapers library fallback
    recipe_scraper_notes = parse_recipe_scrapers_fallback(html_str, source_url)
    if recipe_scraper_notes:
        return recipe_scraper_notes

    # 3. Tier 3: Fallback to Heuristic HTML menu parsing
    return parse_heuristic_html_menu(html_str, source_url)
