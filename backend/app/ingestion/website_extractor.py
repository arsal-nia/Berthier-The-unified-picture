import time
from typing import List, Set
import httpx
from bs4 import BeautifulSoup, Tag
from app.ingestion.document_extractor import ExtractedSection
from app.core.security import validate_url_for_ssrf


_NOISE_TAGS = {
    "script", "style", "noscript", "svg", "iframe", "canvas",
    "template", "nav", "footer", "aside", "form", "button",
    "input", "select", "textarea",
}

_NOISE_ROLES = {"navigation", "banner", "complementary", "contentinfo", "search"}

_NOISE_ID_CLASS_TOKENS = {
    "sidenav", "leftmenuinner", "mysidenav", "pagetop", "topnav",
    "sidesection", "w3-sidebar", "nextprev", "user-profile-bottom-wrapper",
    "leftbar", "rightbar", "sidebar", "cookie-consent", "cookie-banner",
    "advertisement", "ad-container", "ads", "social-share", "share-buttons",
    "comments-section", "comments", "breadcrumb", "breadcrumbs", "related-posts",
}

_CONTENT_SELECTORS = [
    "#main",
    "main",
    "article",
    '[role="main"]',
    ".article-content",
    ".entry-content",
    ".post-content",
    ".markdown-body",
    ".tutorial-content",
    ".main-content",
    "#content",
    ".content",
]

_CODE_CLASS_TOKENS = {"w3-code", "code-container", "code-block", "highlight", "hljs", "prism-code"}
_HEADING_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
_LEAF_TEXT_TAGS = {"p", "li", "blockquote", "dt", "dd"}


class WebsiteExtractor:
    def __init__(self, timeout: float = 20.0, max_retries: int = 2):
        self.timeout = timeout
        self.max_retries = max_retries

    def _fetch_url(self, url: str) -> httpx.Response:
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Cache-Control": "no-cache",
            "Upgrade-Insecure-Requests": "1",
        }

        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                with httpx.Client(timeout=self.timeout, follow_redirects=True) as client:
                    resp = client.get(url, headers=headers)
                if resp.status_code in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                    time.sleep(0.5 * (attempt + 1))
                    continue
                resp.raise_for_status()
                return resp
            except httpx.HTTPStatusError as e:
                status_code = e.response.status_code
                if status_code in (401, 403):
                    raise RuntimeError(
                        f"Link cannot be scraped: access denied (HTTP {status_code}) for '{url}'."
                    )
                if status_code == 404:
                    raise RuntimeError(f"Link cannot be scraped: page not found (HTTP 404) at '{url}'.")
                if status_code == 429:
                    raise RuntimeError(f"Link cannot be scraped: rate limited (HTTP 429) by '{url}'.")
                raise RuntimeError(f"Link cannot be scraped: HTTP {status_code} error for '{url}'.")
            except httpx.TimeoutException as e:
                last_exc = e
                if attempt < self.max_retries:
                    time.sleep(0.5 * (attempt + 1))
                    continue
            except Exception as e:
                last_exc = e
                break

        raise RuntimeError(f"Link cannot be scraped: failed to fetch '{url}' ({last_exc}).")

    @staticmethod
    def _is_noise_element(tag: Tag) -> bool:
        if not isinstance(tag, Tag) or tag.attrs is None:
            return False
        if tag.name and tag.name.lower() in _NOISE_TAGS:
            return True
        role = (tag.get("role") or "").lower()
        if role in _NOISE_ROLES:
            return True
        if str(tag.get("aria-hidden", "")).lower() == "true":
            return True
        tag_id = (tag.get("id") or "").lower()
        if tag_id in _NOISE_ID_CLASS_TOKENS:
            return True
        classes = [c.lower() for c in (tag.get("class") or [])]
        if any(c in _NOISE_ID_CLASS_TOKENS for c in classes):
            return True
        return False

    @staticmethod
    def _is_code_container(tag: Tag) -> bool:
        name = (tag.name or "").lower()
        if name == "pre":
            return True
        classes = {c.lower() for c in (tag.get("class") or [])}
        return bool(classes & _CODE_CLASS_TOKENS)

    @staticmethod
    def _extract_table_text(table: Tag) -> str:
        rows = []
        for tr in table.find_all("tr"):
            cells = [
                cell.get_text(separator=" ", strip=True)
                for cell in tr.find_all(["th", "td"], recursive=False)
            ]
            if not cells:
                cells = [
                    cell.get_text(separator=" ", strip=True)
                    for cell in tr.find_all(["th", "td"])
                ]
            line = " | ".join(c for c in cells if c)
            if line:
                rows.append(line)
        return "\n".join(rows)

    def _select_main_container(self, soup: BeautifulSoup) -> Tag:
        best_candidate: Tag | None = None
        best_len = 0
        for selector in _CONTENT_SELECTORS:
            for match in soup.select(selector):
                text_len = len(match.get_text(" ", strip=True))
                if text_len > best_len:
                    best_len = text_len
                    best_candidate = match
            if best_candidate is not None and best_len >= 150:
                return best_candidate

        return best_candidate or soup.body or soup

    def _walk_container(
        self,
        node: Tag,
        sections: List[ExtractedSection],
        state: dict,
        visited: Set[int],
    ) -> None:
        for child in node.children:
            if not isinstance(child, Tag):
                continue
            if id(child) in visited:
                continue
            visited.add(id(child))

            tag_name = (child.name or "").lower()

            if tag_name in _HEADING_TAGS:
                text = child.get_text(separator=" ", strip=True)
                if text:
                    if state["texts"]:
                        sections.append(
                            ExtractedSection(text="\n".join(state["texts"]), heading=state["heading"])
                        )
                        state["texts"] = []
                    state["heading"] = text
                continue

            if self._is_code_container(child):
                code_text = child.get_text(separator="\n", strip=True)
                if code_text:
                    state["texts"].append(code_text)
                continue

            if tag_name == "table":
                table_text = self._extract_table_text(child)
                if table_text:
                    state["texts"].append(table_text)
                continue

            if tag_name in _LEAF_TEXT_TAGS:
                # If the block contains nested code/tables/headings, walk its children instead of flattening
                has_nested_special = child.find(["pre", "table", "h1", "h2", "h3", "h4", "h5", "h6"]) is not None
                if not has_nested_special:
                    text = child.get_text(separator=" ", strip=True)
                    if text:
                        state["texts"].append(text)
                    continue

            self._walk_container(child, sections, state, visited)

    def extract(self, url: str) -> List[ExtractedSection]:
        validate_url_for_ssrf(url)
        resp = self._fetch_url(url)

        content_type = (resp.headers.get("content-type") or "").lower()
        if content_type and not any(
            t in content_type for t in ("text/html", "application/xhtml", "text/plain", "text/markdown", "application/xml", "text/xml")
        ):
            raise RuntimeError(
                f"Link cannot be scraped: unsupported content type '{content_type}' at '{url}'."
            )

        if "text/plain" in content_type or "text/markdown" in content_type:
            raw_text = resp.text.strip()
            if not raw_text:
                raise ValueError(f"Link cannot be scraped: no text content found at '{url}'.")
            return [ExtractedSection(text=raw_text, heading=url)]

        soup = BeautifulSoup(resp.content, "html.parser")

        title = ""
        if soup.title and soup.title.string:
            title = soup.title.string.strip()

        # Remove boilerplate / non-content elements
        for tag in list(soup.find_all(self._is_noise_element)):
            tag.decompose()

        container = self._select_main_container(soup)

        sections: List[ExtractedSection] = []
        state = {"heading": title, "texts": []}
        self._walk_container(container, sections, state, set())

        if state["texts"]:
            sections.append(ExtractedSection(text="\n".join(state["texts"]), heading=state["heading"]))

        total_chars = sum(len(s.text) for s in sections)
        if total_chars < 80 and container:
            fallback_text = container.get_text(separator="\n", strip=True)
            if len(fallback_text) > total_chars:
                sections = [ExtractedSection(text=fallback_text, heading=title)]

        if not sections:
            raise ValueError(
                f"Link cannot be scraped: no extractable text content found on '{url}' (the page may require JavaScript)."
            )

        return sections


website_extractor = WebsiteExtractor()
