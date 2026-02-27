"""
search_engine.py
----------------
3-tier web search + URL fetching.

Tier 1  LangChain DuckDuckGoSearchResults  (richest, structured)
Tier 2  duckduckgo-search DDGS             (fast, direct)
Tier 3  DuckDuckGo HTML scrape             (zero extra deps, always works)

The class auto-detects which tier is available at startup.
"""

import re
import json
from urllib.parse import quote_plus
from urllib.request import urlopen, Request
from typing import Any, Dict, List, Tuple

from config import C

# ------------------------------------------------------------------ #
#  OPTIONAL IMPORTS                                                    #
# ------------------------------------------------------------------ #
try:
    from langchain_community.tools import DuckDuckGoSearchResults
    from langchain_community.utilities import DuckDuckGoSearchAPIWrapper
    DDG_LC_OK = True
except ImportError:
    DDG_LC_OK = False

try:
    from duckduckgo_search import DDGS
    DDGS_OK = True
except ImportError:
    DDGS_OK = False

try:
    from bs4 import BeautifulSoup
    BS4_OK = True
except ImportError:
    BS4_OK = False

try:
    import requests as _requests
    REQUESTS_OK = True
except ImportError:
    REQUESTS_OK = False

# ------------------------------------------------------------------ #
#  SHARED HTTP HEADERS                                                 #
# ------------------------------------------------------------------ #
_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
}


# ------------------------------------------------------------------ #
#  ENGINE                                                              #
# ------------------------------------------------------------------ #
class SearchEngine:
    """Web search and URL fetching."""

    def __init__(self) -> None:
        self.tier     : int = 3
        self._ddg_lc          = None

        if DDG_LC_OK:
            try:
                wrapper      = DuckDuckGoSearchAPIWrapper(
                    max_results = 6,
                    region      = "wt-wt",
                    safesearch  = "moderate",
                    time        = "y",
                )
                self._ddg_lc = DuckDuckGoSearchResults(
                    api_wrapper   = wrapper,
                    output_format = "list",
                )
                self.tier = 1
            except Exception:
                pass

        if self.tier == 3 and DDGS_OK:
            self.tier = 2

        tier_labels = {1: "LangChain DDG", 2: "duckduckgo-search", 3: "HTML scraper"}
        print(f"{C.WEB}  Search     : {tier_labels[self.tier]} (Tier {self.tier}){C.RESET}")

    # -------------------------------------------------------------- #
    #  SEARCH                                                          #
    # -------------------------------------------------------------- #
    def search(self, query: str, max_results: int = 5) -> List[Dict[str, str]]:
        """Return list of {title, url, snippet}."""
        if self.tier == 1:
            return self._search_lc(query, max_results)
        if self.tier == 2:
            return self._search_ddgs(query, max_results)
        return self._search_html(query, max_results)

    def _search_lc(self, query: str, n: int) -> List[Dict[str, str]]:
        try:
            raw = self._ddg_lc.run(query)
            results: List[Dict[str, str]] = []
            if isinstance(raw, list):
                for r in raw[:n]:
                    results.append({
                        "title"  : r.get("title",   ""),
                        "url"    : r.get("link",     r.get("url", "")),
                        "snippet": r.get("snippet",  r.get("body", "")),
                    })
            elif isinstance(raw, str):
                for line in raw.split("\n")[:n * 2]:
                    if "http" in line:
                        results.append({"title": line[:60], "url": "", "snippet": line})
            return results if results else self._search_ddgs(query, n)
        except Exception:
            return self._search_ddgs(query, n)

    def _search_ddgs(self, query: str, n: int) -> List[Dict[str, str]]:
        try:
            with DDGS() as ddgs:
                hits = list(ddgs.text(query, max_results=n, region="wt-wt",
                                       safesearch="moderate"))
            return [
                {
                    "title"  : h.get("title", ""),
                    "url"    : h.get("href",  ""),
                    "snippet": h.get("body",  ""),
                }
                for h in hits
            ]
        except Exception:
            return self._search_html(query, n)

    def _search_html(self, query: str, n: int) -> List[Dict[str, str]]:
        try:
            url  = f"https://html.duckduckgo.com/html/?q={quote_plus(query)}"
            html = self._get(url)
            if not html:
                return [{"title": "search failed", "url": "", "snippet": ""}]

            results: List[Dict[str, str]] = []
            if BS4_OK:
                soup = BeautifulSoup(html, "html.parser")
                for div in soup.find_all("div", class_="result__body")[:n]:
                    a    = div.find("a", class_="result__a")
                    snip = div.find("a", class_="result__snippet")
                    if a:
                        results.append({
                            "title"  : a.get_text(strip=True),
                            "url"    : a.get("href", ""),
                            "snippet": snip.get_text(strip=True) if snip else "",
                        })
            else:
                titles = re.findall(r'class="result__a"[^>]*>([^<]+)', html)
                urls   = re.findall(r'href="(https?://[^"]+)"', html)
                for t, u in zip(titles[:n], urls[:n]):
                    results.append({"title": t, "url": u, "snippet": ""})

            return results or [{"title": "no results", "url": "", "snippet": ""}]
        except Exception as e:
            return [{"title": "error", "url": "", "snippet": str(e)}]

    # -------------------------------------------------------------- #
    #  FETCH URL                                                       #
    # -------------------------------------------------------------- #
    def fetch_url(self, url: str, timeout: int = 8) -> Dict[str, Any]:
        """Fetch a URL and return clean readable text."""
        try:
            html = self._get(url, timeout=timeout)
            if html is None:
                return {"ok": False, "url": url, "error": "fetch failed", "text": ""}
            title, text = self._parse_html(html, url)
            return {"ok": True, "url": url, "title": title, "text": text[:6000]}
        except Exception as e:
            return {"ok": False, "url": url, "error": str(e), "text": ""}

    # -------------------------------------------------------------- #
    #  INTERNAL HTTP                                                   #
    # -------------------------------------------------------------- #
    def _get(self, url: str, timeout: int = 8) -> str | None:
        try:
            if REQUESTS_OK:
                return _requests.get(url, headers=_HEADERS, timeout=timeout).text
            req = Request(url, headers=_HEADERS)
            with urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", errors="ignore")
        except Exception:
            return None

    # -------------------------------------------------------------- #
    #  HTML PARSING                                                    #
    # -------------------------------------------------------------- #
    @staticmethod
    def _parse_html(html: str, url: str = "") -> Tuple[str, str]:
        if BS4_OK:
            soup  = BeautifulSoup(html, "html.parser")
            title = (soup.title.string or url).strip()
            for tag in soup(["script","style","nav","header","footer",
                              "aside","form","iframe","noscript"]):
                tag.decompose()
            lines = [l.strip() for l in soup.get_text("\n").splitlines() if l.strip()]
            return title, "\n".join(lines)

        title_m = re.search(r"<title[^>]*>([^<]+)</title>", html, re.I)
        title   = title_m.group(1).strip() if title_m else url
        text    = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()
        return title, text