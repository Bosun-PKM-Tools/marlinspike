import pytest
from marlinspike.adapters.web_clipper import extract_article

@pytest.fixture
def sample_html():
    return """
    <html>
        <head>
            <title>Test Page Title</title>
        </head>
        <body>
            <header>
                <nav>
                    <a href="/home">Home</a> | <a href="/about">About</a>
                </nav>
            </header>
            <main>
                <article>
                    <h1>My Main Article Heading</h1>
                    <p>This is the first paragraph of the core content which has high text density.</p>
                    <p>This is the second paragraph of the core content. We love writing structured markdown text!</p>
                </article>
            </main>
            <aside>
                <h3>Sidebar Widget</h3>
                <p>Some unrelated link lists and ads go here.</p>
            </aside>
            <footer>
                <p>&copy; 2026 My Web Site. All rights reserved.</p>
            </footer>
        </body>
    </html>
    """

def test_extract_article_mode(sample_html):
    res = extract_article(sample_html, mode="article")
    assert res["title"] == "Test Page Title"
    assert "My Main Article Heading" in res["body"]
    assert "first paragraph" in res["body"]
    # Boilerplate elements (header, footer, nav, aside) should be removed
    assert "Sidebar Widget" not in res["body"]
    assert "rights reserved" not in res["body"]

def test_extract_simplified_mode(sample_html):
    res = extract_article(sample_html, mode="simplified")
    assert res["title"] == "Test Page Title"
    assert "My Main Article Heading" in res["body"]
    # Links should be stripped to plain text
    assert "[Home]" not in res["body"]
    assert "Home" not in res["body"]  # Header link was extracted by boilerplate anyway

def test_extract_full_page(sample_html):
    res = extract_article(sample_html, mode="page")
    # Page mode keeps all content (except boilerplate scripts/styles)
    assert "My Main Article Heading" in res["body"]
