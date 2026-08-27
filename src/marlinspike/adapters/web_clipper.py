import re
from bs4 import BeautifulSoup, Comment
from markdownify import markdownify as md

def extract_article(html_content: str, mode: str = "article") -> dict:
    """
    Extract article content from HTML using DOM text-density heuristics.
    Mimics Evernote Web Clipper's main capture modes:
    - 'article': extracts the highest density container node, converting to markdown.
    - 'simplified': extracts main article text and headings, stripping media and link references.
    - 'page': converts the full document body.
    """
    if not html_content.strip():
        return {"title": "Untitled Note", "body": "", "mode": mode}

    soup = BeautifulSoup(html_content, "html.parser")

    # 1. Try to extract page title
    title_tag = soup.find("title") or soup.find("h1")
    title = title_tag.get_text().strip() if title_tag else "Untitled Note"

    # Remove comments
    for comment in soup.find_all(string=lambda text: isinstance(text, Comment)):
        comment.extract()

    # Define boilerplate tags to remove
    boilerplate_tags = ["script", "style", "nav", "footer", "header", "form", "iframe", "aside", "noscript", "svg"]
    
    # In simplified mode, we also remove images and links to leave only clean text
    if mode == "simplified":
        boilerplate_tags.extend(["img", "video", "audio"])

    # 2. Extract boilerplate elements
    for tag in soup.find_all(boilerplate_tags):
        tag.extract()

    body = soup.find("body") or soup
    
    target_node = body

    if mode in ("article", "simplified"):
        # Heuristic: Find container with the highest text density
        # Density = Text Length / (Tag Count + 1)
        best_node = body
        max_density = -1.0

        # We evaluate divs, sections, articles, and main containers
        for container in body.find_all(["div", "section", "article", "main"]):
            # Get clean text length
            text_len = len(re.sub(r"\s+", "", container.get_text()))
            if text_len < 100:  # Skip empty or very small containers
                continue
                
            # Count child tags
            tag_count = len(container.find_all())
            density = text_len / (tag_count + 1)

            # Heuristic bonus for semantic tag names
            if container.name in ("article", "main"):
                density *= 1.5

            if density > max_density:
                max_density = density
                best_node = container

        target_node = best_node

    # In simplified mode, we also strip links by replacing them with their text content
    if mode == "simplified":
        for a in target_node.find_all("a"):
            a.replace_with(a.get_text())

    # 3. Convert target DOM node to clean Markdown
    markdown_content = md(str(target_node), heading_style="ATX").strip()
    # Normalize multiple blank lines
    markdown_content = re.sub(r"\n{3,}", "\n\n", markdown_content)

    return {
        "title": title,
        "body": markdown_content,
        "mode": mode
    }
