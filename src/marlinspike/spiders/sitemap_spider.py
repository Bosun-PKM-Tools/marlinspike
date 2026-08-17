"""Global Sitemap & International Seed Crawler Engine."""

from __future__ import annotations

import gzip
import io
import logging
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import List, Set

from marlinspike.canonical.models import CanonicalNote
from marlinspike.parsers.menu import parse_menu_html
from marlinspike.spiders.base_spider import BaseSpider

logger = logging.getLogger("marlinspike.spiders.sitemap")


class SitemapSpider(BaseSpider):
    """Spider that parses domain sitemap.xml / sitemap_index.xml files to discover and extract recipes at scale."""

    def __init__(
        self,
        domain: str,
        sitemap_url: str | None = None,
        delay_seconds: float = 1.0,
        max_pages: int = 50,
        user_agent: str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) BosunSitemapSpider/1.0",
    ) -> None:
        super().__init__(
            domain=domain,
            delay_seconds=delay_seconds,
            max_pages=max_pages,
            user_agent=user_agent,
        )
        self.sitemap_url = sitemap_url or f"https://{self.domain}/sitemap.xml"

    def auto_discover_sitemaps(self) -> List[str]:
        """Parses robots.txt to auto-discover sitemap URLs for the domain."""
        robots_url = f"https://{self.domain}/robots.txt"
        discovered: List[str] = []
        html = self.fetch_page(robots_url)
        if html:
            for line in html.splitlines():
                if line.lower().startswith("sitemap:"):
                    s_url = line.split(":", 1)[1].strip()
                    if s_url:
                        discovered.append(s_url)
        if not discovered:
            discovered.append(f"https://{self.domain}/sitemap.xml")
            discovered.append(f"https://{self.domain}/sitemap_index.xml")
        return discovered

    def fetch_sitemap_xml(self, url: str) -> str | None:
        """Fetches raw sitemap XML, handling gzipped (.xml.gz) streams automatically."""
        req = urllib.request.Request(url, headers={"User-Agent": self.user_agent})
        try:
            with urllib.request.urlopen(req, timeout=15) as response:
                content = response.read()
                if url.endswith(".gz") or content[:2] == b"\x1f\x8b":
                    with gzip.GzipFile(fileobj=io.BytesIO(content)) as gz:
                        return gz.read().decode("utf-8", errors="replace")
                return content.decode("utf-8", errors="replace")
        except Exception as err:
            logger.warning(f"[SitemapSpider] Failed to fetch sitemap '{url}': {err}")
            return None

    def parse_sitemap_urls(self, xml_str: str) -> List[str]:
        """Extracts location URLs (<loc> tags) from sitemap XML content."""
        discovered: Set[str] = set()
        # Regex extraction fallback handles XML with default or custom namespaces reliably
        pattern = re.compile(r"<loc>(.*?)</loc>", re.IGNORECASE | re.DOTALL)
        matches = pattern.findall(xml_str)
        for match in matches:
            url = match.strip()
            if url:
                discovered.add(url)
        return list(discovered)

    def crawl(self) -> List[CanonicalNote]:
        results: List[CanonicalNote] = []
        logger.info(f"[SitemapSpider] Initiating sitemap discovery for {self.domain} via {self.sitemap_url}")

        sitemap_content = self.fetch_sitemap_xml(self.sitemap_url)
        if not sitemap_content:
            logger.warning(f"[SitemapSpider] Could not load primary sitemap. Falling back to base generic crawl.")
            return super().crawl()

        all_urls = self.parse_sitemap_urls(sitemap_content)
        sitemap_indexes = [u for u in all_urls if "sitemap" in u.lower() and u != self.sitemap_url]
        target_urls = [u for u in all_urls if "sitemap" not in u.lower()]

        # Expand sub-sitemaps if index present
        for sub_sitemap in sitemap_indexes[:5]:
            sub_xml = self.fetch_sitemap_xml(sub_sitemap)
            if sub_xml:
                sub_urls = self.parse_sitemap_urls(sub_xml)
                for su in sub_urls:
                    if "sitemap" not in su.lower():
                        target_urls.append(su)

        logger.info(f"[SitemapSpider] Discovered {len(target_urls)} candidate URL(s) from sitemap.")

        # Crawl discovered target recipe URLs up to max_pages
        for url in target_urls:
            if len(self.visited_urls) >= self.max_pages:
                break
            if url in self.visited_urls:
                continue

            self.visited_urls.add(url)
            logger.info(f"[SitemapSpider] Ingesting ({len(self.visited_urls)}/{self.max_pages}): {url}")

            html_content = self.fetch_page(url)
            if not html_content:
                continue

            extracted_notes = parse_menu_html(html_content, source_url=url)
            if extracted_notes:
                logger.info(f"[SitemapSpider] Successfully extracted {len(extracted_notes)} item(s) from {url}")
                results.extend(extracted_notes)

        return results
