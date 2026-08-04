"""Generic menu & recipe crawling spider implementation."""

from __future__ import annotations

import logging
from typing import List

from marlinspike.canonical.models import CanonicalNote
from marlinspike.parsers.menu import parse_menu_html
from marlinspike.spiders.base_spider import BaseSpider

logger = logging.getLogger("marlinspike.spiders.generic")


class GenericMenuSpider(BaseSpider):
    """Spider that crawls domain URLs, discovers links, and extracts menus/recipes into CanonicalNotes."""

    def crawl(self) -> List[CanonicalNote]:
        results: List[CanonicalNote] = []
        queue: List[str] = list(self.start_urls)

        while queue and len(self.visited_urls) < self.max_pages:
            url = queue.pop(0)
            if url in self.visited_urls:
                continue

            self.visited_urls.add(url)
            logger.info(f"[GenericMenuSpider] Crawling ({len(self.visited_urls)}/{self.max_pages}): {url}")

            html_content = self.fetch_page(url)
            if not html_content:
                continue

            # Extract recipes / menus from page HTML
            extracted_notes = parse_menu_html(html_content, source_url=url)
            if extracted_notes:
                logger.info(f"[GenericMenuSpider] Extracted {len(extracted_notes)} menu/recipe item(s) from {url}")
                results.extend(extracted_notes)

            # Discover child links to continue crawling
            new_links = self.extract_links(html_content, current_url=url)
            for link in new_links:
                if link not in self.visited_urls and link not in queue:
                    queue.append(link)

        return results
