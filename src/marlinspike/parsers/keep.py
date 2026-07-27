import json
import re
from datetime import datetime, timezone
from typing import Dict, Any, Union

def parse_keep_json(content: Union[str, Dict[str, Any]]) -> str:
    """
    Parses Google Keep Takeout JSON format into clean Markdown.
    Supports task lists (listContent) with checkbox parsing and metadata frontmatter.
    """
    if isinstance(content, str):
        data = json.loads(content)
    else:
        data = content

    title = data.get("title", "")
    text_content = data.get("textContent", "").strip()
    list_content = data.get("listContent", [])
    labels = [label.get("name", "") for label in data.get("labels", []) if label.get("name")]
    
    # Time stamps (Usec is microseconds since epoch)
    created_usec = data.get("createdTimestampUsec")
    updated_usec = data.get("userEditedTimestampUsec")
    
    created_str = ""
    if created_usec:
        created_str = datetime.fromtimestamp(created_usec / 1000000.0, tz=timezone.utc).isoformat().replace("+00:00", "Z")
        
    updated_str = ""
    if updated_usec:
        updated_str = datetime.fromtimestamp(updated_usec / 1000000.0, tz=timezone.utc).isoformat().replace("+00:00", "Z")

    is_archived = data.get("isArchived", False)
    is_pinned = data.get("isPinned", False)
    is_trashed = data.get("isTrashed", False)
    color = data.get("color", "DEFAULT")

    # Build Frontmatter
    frontmatter = []
    frontmatter.append("---")
    if not title:
        frontmatter.append('title: ""')
    else:
        frontmatter.append(f"title: {json.dumps(title) if ':' in title or ',' in title else title}")
    if created_str:
        frontmatter.append(f"created: {created_str}")
    if updated_str:
        frontmatter.append(f"updated: {updated_str}")
    if labels:
        frontmatter.append("labels:")
        for label in labels:
            frontmatter.append(f"  - {label}")
    frontmatter.append(f"is_archived: {str(is_archived).lower()}")
    frontmatter.append(f"is_pinned: {str(is_pinned).lower()}")
    frontmatter.append(f"is_trashed: {str(is_trashed).lower()}")
    frontmatter.append(f"color: {color}")
    frontmatter.append("---")
    frontmatter_str = "\n".join(frontmatter)

    # Build Body
    body_parts = []
    
    # Title header (optional, but typical for markdown note)
    # If the user did not specify a title, we don't write an empty header
    if title:
        body_parts.append(f"# {title}\n")

    if text_content:
        body_parts.append(text_content)
        
    if list_content:
        list_items = []
        for item in list_content:
            text = item.get("text", "").strip()
            is_checked = item.get("isChecked", False)
            checkbox = "[x]" if is_checked else "[ ]"
            list_items.append(f"- {checkbox} {text}")
        if list_items:
            # Separate text content and list if both exist
            if text_content:
                body_parts.append("")
            body_parts.append("\n".join(list_items))

    body_str = "\n".join(body_parts)
    return f"{frontmatter_str}\n\n{body_str}"
