import json
import xml.etree.ElementTree as ET
from bs4 import BeautifulSoup
from typing import List, Dict, Any

def parse_pocket_export(html_content: str) -> List[Dict[str, Any]]:
    """Parses Pocket's HTML export file, extracting reading list links."""
    soup = BeautifulSoup(html_content, "html.parser")
    bookmarks = []
    
    # Pocket lists are simple <li><a href="..." time_added="..." tags="...">Title</a></li>
    for a in soup.find_all("a"):
        href = a.get("href")
        if not href:
            continue
            
        tags = a.get("tags", "")
        bookmarks.append({
            "title": a.get_text() or href,
            "url": href,
            "time_added": a.get("time_added"),
            "tags": [t.strip() for t in tags.split(",") if t.strip()] if tags else [],
            "source": "pocket"
        })
    return bookmarks

def parse_instapaper_csv(csv_content: str) -> List[Dict[str, Any]]:
    """Parses Instapaper's CSV export (URL, Title, Selection, Folder, Timestamp)."""
    import csv
    import io
    
    bookmarks = []
    f = io.StringIO(csv_content.strip())
    reader = csv.reader(f)
    try:
        header = next(reader) # skip headers
    except StopIteration:
        return []
        
    for row in reader:
        if len(row) < 5:
            continue
        bookmarks.append({
            "url": row[0],
            "title": row[1],
            "selection": row[2], # Highlighted text
            "folder": row[3],    # folder/tags
            "timestamp": row[4],
            "source": "instapaper"
        })
    return bookmarks

def parse_opml_subscriptions(opml_content: str) -> List[Dict[str, Any]]:
    """Parses Feedly / Inoreader OPML XML subscriptions lists."""
    try:
        root = ET.fromstring(opml_content)
    except Exception:
        return []
        
    feeds = []
    # OPML nested structures contain outline nodes with xmlUrl attributes
    for outline in root.findall(".//outline"):
        xml_url = outline.get("xmlUrl")
        if xml_url:
            feeds.append({
                "title": outline.get("title") or outline.get("text") or xml_url,
                "xml_url": xml_url,
                "html_url": outline.get("htmlUrl"),
                "category": outline.get("category") or "",
                "source": "rss-opml"
            })
    return feeds
