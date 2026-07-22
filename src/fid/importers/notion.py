import os
import re
from pathlib import Path
from typing import List, Dict, Any

# Notion UUID suffix pattern: e.g. "My Page Name 9f8e4b8a7c6f4b7a8d8e0f1a2b3c4d5e"
UUID_PATTERN = re.compile(r"\s+[a-f0-9]{32}$")

def strip_notion_uuid(name: str) -> str:
    """Strips the 32-character Notion UUID hash suffix from a filename or directory name."""
    stem = Path(name).stem
    suffix = Path(name).suffix
    
    match = UUID_PATTERN.search(stem)
    if match:
        cleaned_stem = UUID_PATTERN.sub("", stem)
        return f"{cleaned_stem}{suffix}"
    return name

def sanitize_notion_vault(vault_path: str) -> List[str]:
    """
    Scrub directory names, file names, and internal markdown link paths 
    to remove Notion's auto-generated UUID hashes.
    """
    target_dir = Path(vault_path)
    if not target_dir.exists() or not target_dir.is_dir():
        return ["Error: Target vault directory does not exist."]

    renames = []
    
    # Step 1: Rename files and folders (bottom-up to avoid invalidating paths)
    for root, dirs, files in os.walk(target_dir, topdown=False):
        # Rename files
        for file in files:
            file_path = Path(root) / file
            cleaned_name = strip_notion_uuid(file)
            if cleaned_name != file:
                new_path = file_path.with_name(cleaned_name)
                # Resolve name collisions
                counter = 1
                while new_path.exists():
                    new_path = file_path.with_name(f"{Path(cleaned_name).stem}_{counter}{Path(cleaned_name).suffix}")
                    counter += 1
                file_path.rename(new_path)
                renames.append(f"File: {file_path.name} -> {new_path.name}")
                
        # Rename folders
        for folder in dirs:
            folder_path = Path(root) / folder
            cleaned_name = strip_notion_uuid(folder)
            if cleaned_name != folder:
                new_path = folder_path.with_name(cleaned_name)
                # Resolve collisions
                counter = 1
                while new_path.exists():
                    new_path = folder_path.with_name(f"{cleaned_name}_{counter}")
                    counter += 1
                folder_path.rename(new_path)
                renames.append(f"Folder: {folder_path.name} -> {new_path.name}")

    # Step 2: Clean internal WikiLinks and Markdown links inside .md files
    for root, _, files in os.walk(target_dir):
        for file in files:
            if file.endswith(".md"):
                md_path = Path(root) / file
                try:
                    text = md_path.read_text(encoding="utf-8")
                except Exception:
                    continue
                
                # Replace links pointing to UUID-named files
                # Pattern matches standard markdown links: [text](path)
                def replace_md_link(match):
                    link_text = match.group(1)
                    link_dest = match.group(2)
                    # Decode URL characters like %20
                    decoded_dest = link_dest.replace("%20", " ")
                    
                    # Remove UUID from destination path segments
                    cleaned_segments = []
                    for seg in decoded_dest.split("/"):
                        cleaned_segments.append(strip_notion_uuid(seg))
                    
                    cleaned_dest = "/".join(cleaned_segments).replace(" ", "%20")
                    return f"[{link_text}]({cleaned_dest})"

                cleaned_text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", replace_md_link, text)
                
                # Replace internal WikiLinks: [[Link Name 9f8e4b8a7c6f4b7a8d8e0f1a2b3c4d5e]]
                def replace_wiki_link(match):
                    wiki_text = match.group(1)
                    # Split aliases if present: [[Link Name 9f8e...|Alias]]
                    parts = wiki_text.split("|")
                    link_dest = parts[0]
                    alias = f"|{parts[1]}" if len(parts) > 1 else ""
                    
                    cleaned_dest = strip_notion_uuid(link_dest.strip())
                    return f"[[{cleaned_dest}{alias}]]"

                cleaned_text = re.sub(r"\[\[([^\]]+)\]\]", replace_wiki_link, cleaned_text)
                
                if cleaned_text != text:
                    md_path.write_text(cleaned_text, encoding="utf-8")
                    
    return renames
