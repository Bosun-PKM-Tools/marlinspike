"""Tier 3 (OCR & PDF Text) Visual Menu Parser."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import List
from marlinspike.canonical.models import CanonicalProperty, CanonicalNote


def parse_menu_image_text(text: str, filename: str = "") -> List[CanonicalNote]:
    """Tier 3 Parser: Transforms raw OCR / scanned PDF menu text into structured Markdown CanonicalNote."""
    if not text or not text.strip():
        return []

    now_iso = datetime.now(timezone.utc).isoformat()
    clean_filename = filename or "scanned_menu.png"

    lines = [line.strip() for line in text.splitlines() if line.strip()]
    price_pattern = re.compile(r"(\$|€|£)?\s*(\d{1,3}(?:\.\d{2})?)\s*(\$|€|£)?")

    items = []
    current_section = "Menu Items"

    for i, line in enumerate(lines):
        # Section Header Detection: ALL CAPS or short title line with no price
        if (line.isupper() and len(line) < 35 and not price_pattern.search(line)) or (
            line.endswith(":") and not price_pattern.search(line)
        ):
            current_section = line.strip(":")
            continue

        match = price_pattern.search(line)
        if match:
            price_str = match.group(0).strip()
            item_name = price_pattern.sub("", line).strip(" -:•|")
            if item_name:
                desc = ""
                # Look ahead for description
                if i + 1 < len(lines):
                    nxt = lines[i + 1]
                    if not price_pattern.search(nxt) and not nxt.isupper() and len(nxt) < 200:
                        desc = nxt

                items.append({
                    "section": current_section,
                    "name": item_name,
                    "price": price_str,
                    "description": desc,
                })

    body_lines = [
        f"# Scanned Menu: {clean_filename}",
        f"Source Type: OCR / Visual Intake",
        "\n---\n",
    ]

    if items:
        current_sec = ""
        for item in items:
            if item["section"] != current_sec:
                current_sec = item["section"]
                body_lines.append(f"\n## {current_sec}\n")
            desc_str = f" - *{item['description']}*" if item["description"] else ""
            body_lines.append(f"- **{item['name']}** ({item['price']}){desc_str}")
    else:
        # Fallback if no prices detected: preserve raw OCR layout
        body_lines.append("## Raw OCR Menu Text\n")
        for line in lines:
            body_lines.append(f"- {line}")

    note_id = f"ocr-menu-{re.sub(r'[^a-zA-Z0-9]', '-', clean_filename.lower())[:30]}"
    note = CanonicalNote(
        id=note_id,
        title=f"OCR Menu: {clean_filename}",
        body="\n".join(body_lines),
        created_at=now_iso,
        updated_at=now_iso,
        source_system="ocr_visual_parser",
        type="menu",
        tags=["ocr", "visual_intake", "menu"],
    )
    note.properties["filename"] = CanonicalProperty("filename", clean_filename, "text")
    return [note]
