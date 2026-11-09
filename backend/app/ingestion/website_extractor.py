import httpx
from bs4 import BeautifulSoup
from typing import List
from app.ingestion.document_extractor import ExtractedSection
from app.core.security import validate_url_for_ssrf

class WebsiteExtractor:
    def __init__(self, timeout: float = 15.0):
        self.timeout = timeout

    def extract(self, url: str) -> List[ExtractedSection]:
        validate_url_for_ssrf(url)
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 RAGPlatform/1.0"
        }

        try:
            with httpx.Client(timeout=self.timeout, follow_redirects=True) as client:
                resp = client.get(url, headers=headers)
                resp.raise_for_status()
                html = resp.text
        except Exception as e:
            raise RuntimeError(f"Failed to fetch website '{url}': {str(e)}")

        soup = BeautifulSoup(html, "html.parser")

        # Extract title
        title = ""
        if soup.title and soup.title.string:
            title = soup.title.string.strip()

        # Remove irrelevant elements
        for tag in soup(["script", "style", "nav", "footer", "header", "aside", "noscript", "svg", "form"]):
            tag.decompose()

        sections = []
        # Find main article or body
        container = soup.find("main") or soup.find("article") or soup.find("body") or soup

        current_heading = title
        current_texts = []

        for element in container.find_all(["h1", "h2", "h3", "h4", "p", "li", "pre", "blockquote"]):
            tag_name = element.name.lower()
            text = element.get_text(separator=" ", strip=True)
            if not text:
                continue

            if tag_name in ("h1", "h2", "h3", "h4"):
                if current_texts:
                    sections.append(ExtractedSection(text="\n".join(current_texts), heading=current_heading))
                    current_texts = []
                current_heading = text
            else:
                current_texts.append(text)

        if current_texts:
            sections.append(ExtractedSection(text="\n".join(current_texts), heading=current_heading))

        if not sections and container:
            text = container.get_text(separator="\n", strip=True)
            if text:
                sections.append(ExtractedSection(text=text, heading=title))

        if not sections:
            raise ValueError(f"No extractable text content found on website '{url}'.")

        return sections

website_extractor = WebsiteExtractor()
