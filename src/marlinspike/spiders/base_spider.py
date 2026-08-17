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


import random

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:123.0) Gecko/20100101 Firefox/123.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_3_1) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.3 Safari/605.1.15",
]


class BaseSpider:
    def __init__(
        self,
        domain: str,
        start_urls: List[str] | None = None,
        delay_seconds: float = 1.0,
        max_pages: int = 25,
        user_agent: str | None = None,
    ) -> None:
        self.domain = domain.lower().strip()
        self.start_urls = start_urls or [f"https://{self.domain}"]
        self.delay_seconds = delay_seconds
        self.max_pages = max_pages
        self.user_agent = user_agent
        self.visited_urls: Set[str] = set()
        self.last_request_time: float = 0.0

    def _get_headers(self) -> dict[str, str]:
        ua = self.user_agent or random.choice(USER_AGENTS)
        return {
            "User-Agent": ua,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9,es;q=0.8,fr;q=0.7,it;q=0.6,de;q=0.5,ja;q=0.4,zh;q=0.3,vi;q=0.2",
            "Sec-Ch-Ua": '"Chromium";v="122", "Not(A:Brand";v="24", "Google Chrome";v="122"',
            "Sec-Ch-Ua-Mobile": "?0",
            "Sec-Ch-Ua-Platform": '"Windows"',
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "cross-site",
            "Sec-Fetch-User": "?1",
            "Upgrade-Insecure-Requests": "1",
        }

    def fetch_page(self, url: str, max_retries: int = 2) -> str | None:
        """Fetches page content with polite rate-limiting, browser mimicry, and retry backoff."""
        now = time.time()
        elapsed = now - self.last_request_time
        if elapsed < self.delay_seconds:
            time.sleep(self.delay_seconds - elapsed)

        for attempt in range(max_retries + 1):
            req = urllib.request.Request(url, headers=self._get_headers())
            try:
                self.last_request_time = time.time()
                with urllib.request.urlopen(req, timeout=12) as response:
                    content_type = response.headers.get("Content-Type", "")
                    if "text" not in content_type and "html" not in content_type and "json" not in content_type:
                        return None
                    return response.read().decode("utf-8", errors="replace")
            except urllib.error.HTTPError as http_err:
                if http_err.code in (403, 429, 502, 503) and attempt < max_retries:
                    backoff = (attempt + 1) * 2.0
                    logger.info(f"[Spider] HTTP {http_err.code} on {url}. Retrying in {backoff}s...")
                    time.sleep(backoff)
                else:
                    logger.warning(f"[Spider] Failed to fetch {url}: HTTP {http_err.code}")
                    return None
            except Exception as err:
                logger.warning(f"[Spider] Failed to fetch {url}: {err}")
                return None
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
