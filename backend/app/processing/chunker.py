import hashlib
from typing import List, Optional, Dict, Any
from app.ingestion.document_extractor import ExtractedSection
from app.ingestion.youtube_extractor import YouTubeTranscriptSegment
from app.processing.cleaner import clean_text

class ChunkData:
    def __init__(
        self,
        text: str,
        chunk_index: int,
        page_number: Optional[int] = None,
        heading_path: Optional[str] = None,
        start_timestamp: Optional[str] = None,
        end_timestamp: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ):
        self.text = text
        self.chunk_index = chunk_index
        self.page_number = page_number
        self.heading_path = heading_path
        self.start_timestamp = start_timestamp
        self.end_timestamp = end_timestamp
        self.metadata = metadata or {}
        self.content_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()

class TextChunker:
    def __init__(self, chunk_size: int = 800, chunk_overlap: int = 150):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def chunk_sections(self, sections: List[ExtractedSection]) -> List[ChunkData]:
        chunks: List[ChunkData] = []
        global_index = 0

        for sec in sections:
            cleaned = clean_text(sec.text)
            if not cleaned:
                continue

            # If section is small enough, keep as single chunk
            if len(cleaned) <= self.chunk_size:
                chunks.append(
                    ChunkData(
                        text=cleaned,
                        chunk_index=global_index,
                        page_number=sec.page_number,
                        heading_path=sec.heading,
                    )
                )
                global_index += 1
                continue

            # Split by paragraphs or sentences
            start = 0
            while start < len(cleaned):
                end = min(start + self.chunk_size, len(cleaned))
                if end < len(cleaned):
                    # Try to break at a newline or sentence boundary
                    break_point = cleaned.rfind("\n\n", start, end)
                    if break_point == -1 or break_point <= start + self.chunk_overlap:
                        break_point = cleaned.rfind(". ", start, end)
                    if break_point != -1 and break_point > start + self.chunk_overlap:
                        end = break_point + 1

                sub_text = clean_text(cleaned[start:end])
                if sub_text:
                    chunks.append(
                        ChunkData(
                            text=sub_text,
                            chunk_index=global_index,
                            page_number=sec.page_number,
                            heading_path=sec.heading,
                        )
                    )
                    global_index += 1

                if end >= len(cleaned):
                    break
                start = max(end - self.chunk_overlap, start + 1)

        return chunks

    def chunk_transcript(self, segments: List[YouTubeTranscriptSegment]) -> List[ChunkData]:
        chunks: List[ChunkData] = []
        if not segments:
            return chunks

        global_index = 0
        current_texts = []
        start_ts = segments[0].format_timestamp()
        end_ts = segments[0].format_timestamp()
        current_len = 0

        for seg in segments:
            text = clean_text(seg.text)
            if not text:
                continue

            if current_len + len(text) > self.chunk_size and current_texts:
                combined_text = " ".join(current_texts)
                chunks.append(
                    ChunkData(
                        text=combined_text,
                        chunk_index=global_index,
                        start_timestamp=start_ts,
                        end_timestamp=end_ts,
                        metadata={"type": "youtube_transcript"},
                    )
                )
                global_index += 1
                current_texts = [text]
                start_ts = seg.format_timestamp()
                end_ts = seg.format_timestamp()
                current_len = len(text)
            else:
                current_texts.append(text)
                end_ts = seg.format_timestamp()
                current_len += len(text) + 1

        if current_texts:
            combined_text = " ".join(current_texts)
            chunks.append(
                ChunkData(
                    text=combined_text,
                    chunk_index=global_index,
                    start_timestamp=start_ts,
                    end_timestamp=end_ts,
                    metadata={"type": "youtube_transcript"},
                )
            )

        return chunks

text_chunker = TextChunker()
