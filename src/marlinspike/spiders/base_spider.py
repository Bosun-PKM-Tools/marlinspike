"""Base spider abstractions for polite web menu and recipe crawling."""

from __future__ import annotations

import logging
import re
import time
import urllib.parse
import urllib.request
from typing import List, Set

from marlinspike.canonical.models import CanonicalNote

logger = logging.getLogger("marlinspike.spiders")


class BaseSpider:
    def __init__(
        self,
        domain: str,
        start_urls: List[str] | None = None,
        delay_seconds: float = 1.0,
        max_pages: int = 25,
        user_agent: str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) BosunMenuSpider/1.0",
    ) -> None:
        self.domain = domain.lower().strip()
        self.start_urls = start_urls or [f"https://{self.domain}"]
        self.delay_seconds = delay_seconds
        self.max_pages = max_pages
        self.user_agent = user_agent
        self.visited_urls: Set[str] = set()
        self.last_request_time: float = 0.0

    def fetch_page(self, url: str) -> str | None:
        """Fetches page content with polite rate-limiting and user-agent header."""
        now = time.time()
        elapsed = now - self.last_request_time
        if elapsed < self.delay_seconds:
            time.sleep(self.delay_seconds - elapsed)

        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": self.user_agent,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            },
        )
        try:
            self.last_request_time = time.time()
            with urllib.request.urlopen(req, timeout=10) as response:
                content_type = response.headers.get("Content-Type", "")
                if "text" not in content_type and "html" not in content_type and "json" not in content_type:
                    return None
                return response.read().decode("utf-8", errors="replace")
        except Exception as err:
            logger.warning(f"[Spider] Failed to fetch {url}: {err}")
            return None

    def extract_links(self, html_str: str, current_url: str) -> List[str]:
        """Discovers internal links matching the spider's allowed domain scope."""
        discovered: Set[str] = set()
        pattern = re.compile(r'href=["\']([^"\'#\s]+)["\']', re.IGNORECASE)
        matches = pattern.findall(html_str)

        for href in matches:
            full_url = urllib.parse.urljoin(current_url, href)
            parsed = urllib.parse.urlparse(full_url)
            if parsed.scheme in {"http", "https"}:
                if self.domain in parsed.netloc.lower():
                    # Clean trailing fragment/query if needed
                    clean_url = urllib.parse.urlunparse(
                        (parsed.scheme, parsed.netloc, parsed.path, "", "", "")
                    )
                    discovered.add(clean_url)
        return list(discovered)

    def crawl(self) -> List[CanonicalNote]:
        raise NotImplementedError("Subclasses must implement crawl()")
