import re
from typing import List, Optional
from urllib.parse import urlparse, parse_qs
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import (
    AgeRestricted,
    InvalidVideoId,
    IpBlocked,
    NoTranscriptFound,
    PoTokenRequired,
    RequestBlocked,
    TranscriptsDisabled,
    VideoUnavailable,
    VideoUnplayable,
    YouTubeRequestFailed,
)


class YouTubeTranscriptSegment:
    def __init__(self, text: str, start: float, duration: float):
        self.text = text
        self.start = start
        self.duration = duration

    def format_timestamp(self) -> str:
        minutes = int(self.start // 60)
        seconds = int(self.start % 60)
        return f"{minutes:02d}:{seconds:02d}"


_PREFERRED_LANGUAGES = ["en", "en-US", "en-GB", "en-AU", "en-CA"]


class YouTubeExtractor:
    @staticmethod
    def extract_video_id(url: str) -> Optional[str]:
        if not url:
            return None

        parsed = urlparse(url.strip())
        host = (parsed.hostname or "").lower()
        if not (
            host == "youtu.be"
            or host == "youtube.com"
            or host.endswith(".youtube.com")
            or host == "youtube-nocookie.com"
            or host.endswith(".youtube-nocookie.com")
        ):
            return None

        query_v = parse_qs(parsed.query).get("v")
        if query_v and re.fullmatch(r"[0-9A-Za-z_-]{11}", query_v[0]):
            return query_v[0]

        patterns = [
            r"youtu\.be\/([0-9A-Za-z_-]{11})(?:[?&/#]|$)",
            r"youtube(?:-nocookie)?\.com\/(?:embed|shorts|live|v)\/([0-9A-Za-z_-]{11})(?:[?&/#]|$)",
            r"(?:v=|\/)([0-9A-Za-z_-]{11})(?:[?&/#]|$)",
        ]
        for pattern in patterns:
            match = re.search(pattern, url)
            if match:
                return match.group(1)
        return None

    @staticmethod
    def _fetch_raw_transcript(video_id: str):
        api = YouTubeTranscriptApi()

        # youtube-transcript-api >= 1.0 uses instance methods .list() and .fetch()
        if hasattr(api, "list"):
            transcript_list = api.list(video_id)
            try:
                transcript_obj = transcript_list.find_transcript(_PREFERRED_LANGUAGES)
            except NoTranscriptFound:
                transcript_obj = next(iter(transcript_list), None)
                if transcript_obj is None:
                    raise NoTranscriptFound(video_id, _PREFERRED_LANGUAGES, transcript_list)
            return transcript_obj.fetch()

        # Backward compatibility with youtube-transcript-api 0.6.x
        if hasattr(YouTubeTranscriptApi, "list_transcripts"):
            transcript_list = YouTubeTranscriptApi.list_transcripts(video_id)
            try:
                transcript_obj = transcript_list.find_transcript(_PREFERRED_LANGUAGES)
            except NoTranscriptFound:
                transcript_obj = next(iter(transcript_list), None)
                if transcript_obj is None:
                    raise NoTranscriptFound(video_id, _PREFERRED_LANGUAGES, transcript_list)
            return transcript_obj.fetch()

        return YouTubeTranscriptApi.get_transcript(video_id)

    def extract(self, url: str) -> List[YouTubeTranscriptSegment]:
        video_id = self.extract_video_id(url)
        if not video_id:
            raise ValueError(f"Invalid YouTube URL: could not extract a valid 11-character video ID from '{url}'.")

        try:
            transcript = self._fetch_raw_transcript(video_id)
        except TranscriptsDisabled:
            raise RuntimeError("No transcript available: transcripts are disabled for this YouTube video.")
        except NoTranscriptFound:
            raise RuntimeError("No transcript available for this YouTube video.")
        except VideoUnavailable:
            raise RuntimeError("YouTube video is unavailable, private, or has been removed.")
        except VideoUnplayable:
            raise RuntimeError("YouTube video is unplayable and its transcript cannot be retrieved.")
        except AgeRestricted:
            raise RuntimeError("YouTube video is age-restricted and requires authentication.")
        except InvalidVideoId:
            raise RuntimeError(f"Invalid YouTube video ID '{video_id}'.")
        except (IpBlocked, RequestBlocked):
            raise RuntimeError("YouTube blocked the transcript request (rate-limited or IP blocked). Please try again later.")
        except PoTokenRequired:
            raise RuntimeError("YouTube requires a PO token to access transcripts for this video.")
        except YouTubeRequestFailed as e:
            raise RuntimeError(f"Failed to connect to YouTube to retrieve transcript: {e}")
        except Exception as e:
            raise RuntimeError(f"Failed to retrieve YouTube transcript: {e}")

        segments: List[YouTubeTranscriptSegment] = []
        for item in transcript:
            if isinstance(item, dict):
                text = (item.get("text") or "").strip()
                start = float(item.get("start", 0.0))
                duration = float(item.get("duration", 0.0))
            else:
                text = (getattr(item, "text", None) or "").strip()
                start = float(getattr(item, "start", 0.0))
                duration = float(getattr(item, "duration", 0.0))

            if text:
                segments.append(YouTubeTranscriptSegment(text=text, start=start, duration=duration))

        if not segments:
            raise RuntimeError("No transcript available: YouTube returned an empty transcript.")

        return segments


youtube_extractor = YouTubeExtractor()
