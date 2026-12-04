from __future__ import annotations

from veupathdb import strip_html_tags
from veupathdb.wdk import WDKSearch


def search_display_name(search: WDKSearch) -> str:
    return strip_html_tags(search.display_name) or search.url_segment
