import re
from typing import List, Optional
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import TranscriptsDisabled, NoTranscriptFound, VideoUnavailable

class YouTubeTranscriptSegment:
    def __init__(self, text: str, start: float, duration: float):
        self.text = text
        self.start = start
        self.duration = duration

    def format_timestamp(self) -> str:
        minutes = int(self.start // 60)
        seconds = int(self.start % 60)
        return f"{minutes:02d}:{seconds:02d}"

class YouTubeExtractor:
    @staticmethod
    def extract_video_id(url: str) -> Optional[str]:
        patterns = [
            r"(?:v=|\/)([0-9A-Za-z_-]{11}).*",
            r"youtu\.be\/([0-9A-Za-z_-]{11})",
            r"youtube\.com\/embed\/([0-9A-Za-z_-]{11})",
            r"youtube\.com\/shorts\/([0-9A-Za-z_-]{11})",
        ]
        for pattern in patterns:
            match = re.search(pattern, url)
            if match:
                return match.group(1)
        return None

    def extract(self, url: str) -> List[YouTubeTranscriptSegment]:
        video_id = self.extract_video_id(url)
        if not video_id:
            raise ValueError(f"Could not extract a valid 11-character YouTube video ID from URL: '{url}'")

        try:
            # First try directly fetching available transcript (works across multiple languages)
            # In youtube-transcript-api 1.x, YouTubeTranscriptApi is an object or class method
            # Use YouTubeTranscriptApi.get_transcript if available, or instantiate if needed
            api = YouTubeTranscriptApi()
            if hasattr(api, "get_transcript"):
                transcript = api.get_transcript(video_id)
            elif hasattr(YouTubeTranscriptApi, "get_transcript"):
                transcript = YouTubeTranscriptApi.get_transcript(video_id)
            else:
                # Fallback to list_transcripts
                transcript_list = YouTubeTranscriptApi.list_transcripts(video_id)
                t = transcript_list.find_transcript(['en', 'en-US', 'es', 'fr', 'de'])
                transcript = t.fetch()
        except TranscriptsDisabled:
            raise RuntimeError(f"Transcripts are disabled for YouTube video ID '{video_id}'.")
        except NoTranscriptFound:
            raise RuntimeError(f"No transcript found for YouTube video ID '{video_id}'.")
        except VideoUnavailable:
            raise RuntimeError(f"YouTube video ID '{video_id}' is unavailable or private.")
        except Exception as e:
            # Check if get_transcript is directly callable or needs alternate languages
            try:
                transcript_list = YouTubeTranscriptApi.list_transcripts(video_id)
                t = next(iter(transcript_list))
                transcript = t.fetch()
            except Exception:
                raise RuntimeError(f"Failed to retrieve transcript for YouTube video '{url}': {str(e)}")

        segments = []
        for item in transcript:
            text = (item.get("text") or "").strip()
            if text:
                segments.append(
                    YouTubeTranscriptSegment(
                        text=text,
                        start=float(item.get("start", 0.0)),
                        duration=float(item.get("duration", 0.0)),
                    )
                )

        if not segments:
            raise RuntimeError(f"YouTube video '{video_id}' returned an empty transcript.")

        return segments

youtube_extractor = YouTubeExtractor()
