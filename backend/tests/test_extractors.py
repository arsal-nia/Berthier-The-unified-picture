from types import SimpleNamespace
from unittest.mock import MagicMock, patch
import httpx
import pytest
from fastapi.testclient import TestClient
from youtube_transcript_api._errors import NoTranscriptFound, TranscriptsDisabled, VideoUnavailable

from app.database.session import init_db
from app.ingestion.website_extractor import WebsiteExtractor
from app.ingestion.youtube_extractor import YouTubeExtractor
from main import app


W3SCHOOLS_SAMPLE_HTML = """
<!DOCTYPE html>
<html>
<head><title>Python Lists - W3Schools</title></head>
<body>
  <div id="topnav"><a href="/html">HTML</a><a href="/python">Python</a></div>
  <div id="sidenav"><a href="/python/default.asp">Python Home</a></div>
  <div id="main" class="w3-col l10 m12">
    <h1>Python Lists</h1>
    <p>Lists are used to store multiple items in a single variable.</p>
    <h2>Example</h2>
    <div class="w3-example">
      <div class="w3-code notranslate pythonHigh">
thislist = ["apple", "banana", "cherry"]
print(thislist)
      </div>
    </div>
    <h2>List Methods</h2>
    <table class="ws-table-all">
      <tr><th>Method</th><th>Description</th></tr>
      <tr><td>append()</td><td>Adds an element at the end of the list</td></tr>
    </table>
  </div>
  <div id="footer">Footer links</div>
</body>
</html>
"""

GFG_SAMPLE_HTML = """
<!DOCTYPE html>
<html>
<head><title>Binary Search - GeeksforGeeks</title></head>
<body>
  <div class="leftBar">Sidebar menu</div>
  <article class="content">
    <h1>Binary Search Algorithm</h1>
    <p>Binary Search is a searching algorithm used in a sorted array.</p>
    <ul>
      <li><p>Divide the search space into two halves.</p></li>
      <li>Compare the middle element with the target key.</li>
    </ul>
    <div class="code-block">
def binary_search(arr, x):
    return -1
    </div>
  </article>
</body>
</html>
"""


def _mock_httpx_response(status_code: int, content: bytes, content_type: str = "text/html; charset=utf-8"):
    req = httpx.Request("GET", "https://example.com/page")
    return httpx.Response(
        status_code=status_code,
        content=content,
        headers={"content-type": content_type},
        request=req,
    )


def test_website_extractor_w3schools_structure():
    extractor = WebsiteExtractor()
    mock_resp = _mock_httpx_response(200, W3SCHOOLS_SAMPLE_HTML.encode("utf-8"))

    with patch("app.ingestion.website_extractor.validate_url_for_ssrf", return_value="https://www.w3schools.com/python/python_lists.asp"), \
         patch("httpx.Client.get", return_value=mock_resp):
        sections = extractor.extract("https://www.w3schools.com/python/python_lists.asp")

    combined = "\n".join(f"[{s.heading}] {s.text}" for s in sections)
    assert "Python Lists" in combined
    assert "Lists are used to store multiple items" in combined
    assert 'thislist = ["apple", "banana", "cherry"]\nprint(thislist)' in combined
    assert "Method | Description" in combined
    assert "append() | Adds an element" in combined
    assert "Python Home" not in combined
    assert "Footer links" not in combined


def test_website_extractor_gfg_no_duplication():
    extractor = WebsiteExtractor()
    mock_resp = _mock_httpx_response(200, GFG_SAMPLE_HTML.encode("utf-8"))

    with patch("app.ingestion.website_extractor.validate_url_for_ssrf", return_value="https://www.geeksforgeeks.org/binary-search/"), \
         patch("httpx.Client.get", return_value=mock_resp):
        sections = extractor.extract("https://www.geeksforgeeks.org/binary-search/")

    combined = "\n".join(s.text for s in sections)
    assert combined.count("Divide the search space into two halves.") == 1
    assert "def binary_search(arr, x):" in combined
    assert "Sidebar menu" not in combined


def test_website_extractor_403_and_empty_failures():
    extractor = WebsiteExtractor(max_retries=0)

    forbidden_resp = _mock_httpx_response(403, b"Forbidden")
    with patch("app.ingestion.website_extractor.validate_url_for_ssrf", return_value="https://example.com/blocked"), \
         patch("httpx.Client.get", return_value=forbidden_resp):
        with pytest.raises(RuntimeError, match="Link cannot be scraped"):
            extractor.extract("https://example.com/blocked")

    empty_resp = _mock_httpx_response(200, b"<html><body><script>app()</script></body></html>")
    with patch("app.ingestion.website_extractor.validate_url_for_ssrf", return_value="https://example.com/js"), \
         patch("httpx.Client.get", return_value=empty_resp):
        with pytest.raises(ValueError, match="Link cannot be scraped"):
            extractor.extract("https://example.com/js")


def test_youtube_extract_video_id_variants():
    assert YouTubeExtractor.extract_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert YouTubeExtractor.extract_video_id("https://youtu.be/dQw4w9WgXcQ?t=10") == "dQw4w9WgXcQ"
    assert YouTubeExtractor.extract_video_id("https://www.youtube.com/shorts/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert YouTubeExtractor.extract_video_id("https://www.youtube.com/live/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert YouTubeExtractor.extract_video_id("https://www.youtube.com/embed/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert YouTubeExtractor.extract_video_id("https://example.com/not-youtube") is None


def test_youtube_extractor_v1_api_and_errors():
    extractor = YouTubeExtractor()

    mock_transcript_obj = MagicMock()
    mock_transcript_obj.fetch.return_value = [
        SimpleNamespace(text="Hello world", start=0.0, duration=2.5),
        {"text": "Second line", "start": 2.5, "duration": 3.0},
    ]
    mock_list = MagicMock()
    mock_list.find_transcript.return_value = mock_transcript_obj

    with patch("app.ingestion.youtube_extractor.YouTubeTranscriptApi") as mock_api_cls:
        mock_api_cls.return_value.list.return_value = mock_list
        segments = extractor.extract("https://www.youtube.com/watch?v=dQw4w9WgXcQ")

    assert len(segments) == 2
    assert segments[0].text == "Hello world"
    assert segments[1].text == "Second line"

    # TranscriptsDisabled -> clear message
    with patch("app.ingestion.youtube_extractor.YouTubeTranscriptApi") as mock_api_cls:
        mock_api_cls.return_value.list.side_effect = TranscriptsDisabled("dQw4w9WgXcQ")
        with pytest.raises(RuntimeError, match="No transcript available"):
            extractor.extract("https://www.youtube.com/watch?v=dQw4w9WgXcQ")

    # NoTranscriptFound -> clear message
    with patch("app.ingestion.youtube_extractor.YouTubeTranscriptApi") as mock_api_cls:
        mock_api_cls.return_value.list.side_effect = NoTranscriptFound("dQw4w9WgXcQ", ["en"], MagicMock())
        with pytest.raises(RuntimeError, match="No transcript available"):
            extractor.extract("https://www.youtube.com/watch?v=dQw4w9WgXcQ")

    # VideoUnavailable -> clear message
    with patch("app.ingestion.youtube_extractor.YouTubeTranscriptApi") as mock_api_cls:
        mock_api_cls.return_value.list.side_effect = VideoUnavailable("dQw4w9WgXcQ")
        with pytest.raises(RuntimeError, match="unavailable"):
            extractor.extract("https://www.youtube.com/watch?v=dQw4w9WgXcQ")


def test_add_invalid_youtube_url_returns_400():
    init_db()
    with TestClient(app) as client:
        client.post("/api/v1/auth/signup", json={"username": "test_yt_user", "password": "testpassword123"})
        login_res = client.post("/api/v1/auth/login", json={"username": "test_yt_user", "password": "testpassword123"})
        assert login_res.status_code == 200
        kb_res = client.post("/api/v1/knowledge-bases", json={"name": "YT Validation KB"})
        kb_id = kb_res.json()["id"]
        res = client.post(
            f"/api/v1/knowledge-bases/{kb_id}/sources/youtube",
            json={"url": "https://www.youtube.com/watch?v=invalid"},
        )
        assert res.status_code == 400
        assert "video ID" in res.json()["detail"]
        client.delete(f"/api/v1/knowledge-bases/{kb_id}")
