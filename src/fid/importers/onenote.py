import re
from pathlib import Path
from bs4 import BeautifulSoup
from markdownify import markdownify as md

def clean_onenote_html(html_content: str) -> str:
    """
    Parses OneNote HTML page exports, strips bloated styling/metadata, 
    and outputs clean markdown with proper list structure and task checkboxes.
    """
    # 1. Parse HTML
    soup = BeautifulSoup(html_content, "html.parser")
    
    # Remove script tags, styles, and headers
    for element in soup(["script", "style", "meta", "link"]):
        element.decompose()
        
    # 2. Extract checkboxes (OneNote uses custom symbol characters or classes for task lists)
    # Check for spans with checkboxes indicators, e.g. OneNote style: font-family: 'Wingdings' or specific classes
    for span in soup.find_all("span"):
        text = span.get_text()
        style = span.get("style", "")
        # Common Wingdings checkboxes in OneNote exports
        if "Wingdings" in style or "Courier" in style:
            if text in ["o", "q", "x", "r", ""]:
                span.replace_with("[ ] ")
            elif text in ["", "", "n", "þ"]:
                span.replace_with("[x] ")
                
    # 3. Clean table grids (OneNote creates complex nested tables for styling)
    for table in soup.find_all("table"):
        # Strip border/spacing styling
        table.attrs = {}
        for row in table.find_all("tr"):
            row.attrs = {}
            for col in row.find_all(["td", "th"]):
                col.attrs = {}
                
    # 4. Convert cleaned soup to markdown
    markdown = md(str(soup), heading_style="ATX", convert=["table", "ul", "ol", "li", "p", "strong", "em", "br"])
    
    # 5. Regex polish
    # Replace multiple blank lines
    markdown = re.sub(r"\n{3,}", "\n\n", markdown)
    # Normalize markdown check lists
    markdown = re.sub(r"\[\s\]\s+", "- [ ] ", markdown)
    markdown = re.sub(r"\[x\]\s+", "- [x] ", markdown)
    
    return markdown.strip()
