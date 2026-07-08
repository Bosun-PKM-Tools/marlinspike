import json
import re
from datetime import datetime
from typing import Dict, Any, Union, List

def parse_bear_json(content: Union[str, Dict[str, Any]]) -> str:
    """
    Parses Bear note JSON exports into standard Markdown with frontmatter.
    Cleans up duplicate title headers and extracts tags.
    """
    if isinstance(content, str):
        data = json.loads(content)
    else:
        data = content

    title = data.get("title", "").strip()
    text = data.get("text", "").strip()
    
    # Extract times
    created_raw = data.get("creationDate")
    modified_raw = data.get("modificationDate")
    
    # Parse and format times
    created_str = ""
    if created_raw:
        # Standardize date formats (could be ISO format)
        created_str = str(created_raw)
        
    modified_str = ""
    if modified_raw:
        modified_str = str(modified_raw)

    # Extract tags (Bear notes tags list can be explicitly in JSON or embedded in text)
    tags: List[str] = []
    if "tags" in data:
        # If it's a list, clean each tag
        raw_tags = data["tags"]
        if isinstance(raw_tags, list):
            for t in raw_tags:
                if isinstance(t, str):
                    tags.append(t.strip("#").strip())
                elif isinstance(t, dict) and "name" in t:
                    tags.append(t["name"].strip("#").strip())
    
    # Fallback/additional: extract tags embedded in the text (like #tag or #multi-word tag#)
    # Bear tags: hashtags that can contain slashes, and if they contain spaces, are wrapped in #
    # e.g., #todo, #cooking/recipe, #my tag#
    # We copy the text to safely strip matched multi-word tags before searching for single-word tags
    tag_search_text = text
    
    # 1. Extract multi-word tags wrapped in hashes: #some tag#
    multi_word_tags = re.findall(r'(?<!\S)#([a-zA-Z0-9_\-/][a-zA-Z0-9_\-/ ]+?[a-zA-Z0-9_\-/])#', text)
    for mwt in multi_word_tags:
        clean_mwt = mwt.strip()
        if clean_mwt and clean_mwt not in tags:
            tags.append(clean_mwt)
        # Strip this tag from the search text so single-word matcher doesn't match its components
        tag_search_text = tag_search_text.replace(f"#{mwt}#", "")

    # 2. Extract single-word tags: e.g. #todo, #cooking/recipe
    embedded_tags = re.findall(r'(?<!\S)#([a-zA-Z0-9_\-/]+)(?!\S)', tag_search_text)
    for et in embedded_tags:
        clean_et = et.strip()
        if clean_et and clean_et not in tags:
            tags.append(clean_et)

    # Strip the tags from the text to make it clean markdown (optional but nice)
    # For now, let's keep the body text intact but strip duplicate title from the start of the body
    # Bear note text often starts with the title as '# Title'
    clean_text = text
    if title:
        # Match a heading that matches the title
        # E.g. "# Title" or "# Title\n"
        pattern = rf"^#\s+{re.escape(title)}\s*\n*"
        clean_text = re.sub(pattern, "", clean_text, count=1, flags=re.IGNORECASE).strip()

    # Build Frontmatter
    frontmatter = []
    frontmatter.append("---")
    frontmatter.append(f"title: {json.dumps(title) if ':' in title or ',' in title else title}")
    if created_str:
        frontmatter.append(f"created: {created_str}")
    if modified_str:
        frontmatter.append(f"updated: {modified_str}")
    if tags:
        frontmatter.append("tags:")
        for t in tags:
            frontmatter.append(f"  - {t}")
    frontmatter.append("source_system: bear")
    frontmatter.append("---")
    frontmatter_str = "\n".join(frontmatter)

    # Build final Markdown
    body_parts = []
    if title:
        body_parts.append(f"# {title}\n")
    body_parts.append(clean_text)
    
    body_str = "\n".join(body_parts)
    return f"{frontmatter_str}\n\n{body_str}"
