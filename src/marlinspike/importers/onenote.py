import re
from pathlib import Path
from bs4 import BeautifulSoup
from markdownify import markdownify as md

def clean_onenote_html(html_content: str) -> str:
    """
    Parses OneNote HTML page exports, strips bloated styling/metadata, 
    and outputs clean markdown with proper list structure and task checkboxes.
    """
    soup = BeautifulSoup(html_content, "html.parser")
    
    for element in soup(["script", "style", "meta", "link"]):
        element.decompose()
        
    # Translate Wingdings checkboxes to markdown task lists
    for span in soup.find_all("span"):
        text = span.get_text()
        style = span.get("style", "")
        if "Wingdings" in style or "Courier" in style:
            if text in ["o", "q", "x", "r", ""]:
                span.replace_with("[ ] ")
            elif text in ["", "", "n", "þ"]:
                span.replace_with("[x] ")
                
    for table in soup.find_all("table"):
        table.attrs = {}
        for row in table.find_all("tr"):
            row.attrs = {}
            for col in row.find_all(["td", "th"]):
                col.attrs = {}
                
    markdown = md(str(soup), heading_style="ATX", convert=["table", "ul", "ol", "li", "p", "strong", "em", "br"])
    
    # Normalize spacing and list markers
    markdown = re.sub(r"\n{3,}", "\n\n", markdown)
    markdown = re.sub(r"\[\s\]\s+", "- [ ] ", markdown)
    markdown = re.sub(r"\[x\]\s+", "- [x] ", markdown)
    
    return markdown.strip()
