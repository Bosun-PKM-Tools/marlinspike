"""Marlinspike spider module exports."""

from marlinspike.spiders.base_spider import BaseSpider
from marlinspike.spiders.generic_spider import GenericMenuSpider
from marlinspike.spiders.sitemap_spider import SitemapSpider

__all__ = ["BaseSpider", "GenericMenuSpider", "SitemapSpider"]
