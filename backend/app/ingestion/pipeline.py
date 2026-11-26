import hashlib
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from app.database.models import SourceModel, ChunkModel, KnowledgeBaseModel, IngestionJobModel
from app.ingestion.document_extractor import document_extractor
from app.ingestion.website_extractor import website_extractor
from app.ingestion.youtube_extractor import youtube_extractor
from app.processing.chunker import text_chunker, ChunkData
from app.indexing.vector_index import vector_index_service
from app.indexing.graph_index import graph_index_service
from app.indexing.lexical_index import lexical_index_service

class IngestionPipeline:
    def __init__(self, db: Session):
        self.db = db

    def process_source(self, source_id: str) -> Dict[str, Any]:
        source = self.db.query(SourceModel).filter(SourceModel.id == source_id).first()
        if not source:
            raise ValueError(f"Source with ID '{source_id}' not found.")

        kb_id = source.knowledge_base_id
        prev_status = source.status
        source.status = "extracting"
        self.db.commit()

        try:
            # Step 1: Extract
            raw_chunks: List[ChunkData] = []
            if source.source_type == "document":
                sections = document_extractor.extract(source.source_uri)
                raw_chunks = text_chunker.chunk_sections(sections)
            elif source.source_type == "website":
                sections = website_extractor.extract(source.source_uri)
                raw_chunks = text_chunker.chunk_sections(sections)
            elif source.source_type == "youtube":
                segments = youtube_extractor.extract(source.source_uri)
                raw_chunks = text_chunker.chunk_transcript(segments)
            else:
                raise ValueError(f"Unknown source type: {source.source_type}")

            if not raw_chunks:
                raise ValueError("No text content could be extracted from source.")

            # Step 2: Content Hash checking
            full_text = "".join(c.text for c in raw_chunks)
            new_hash = hashlib.sha256(full_text.encode("utf-8")).hexdigest()

            if source.content_hash == new_hash and prev_status == "completed":
                # Unchanged content, restore completed status and skip re-indexing
                source.status = "completed"
                source.error_message = None
                self.db.commit()
                return {"source_id": source_id, "status": "unchanged", "chunk_count": len(raw_chunks)}

            source.content_hash = new_hash
            source.status = "processing"
            self.db.commit()

            # Step 3: Remove old chunk records for this source
            self.db.query(ChunkModel).filter(ChunkModel.source_id == source_id).delete()
            self.db.commit()

            # Step 4: Persist new chunk records
            db_chunks = []
            for item in raw_chunks:
                chk = ChunkModel(
                    source_id=source.id,
                    knowledge_base_id=kb_id,
                    text=item.text,
                    chunk_index=item.chunk_index,
                    page_number=item.page_number,
                    heading_path=item.heading_path,
                    start_timestamp=item.start_timestamp,
                    end_timestamp=item.end_timestamp,
                    content_hash=item.content_hash,
                    metadata_dict=item.metadata,
                )
                self.db.add(chk)
                db_chunks.append(chk)

            self.db.commit()
            for chk in db_chunks:
                self.db.refresh(chk)

            # Step 5: Indexing
            source.status = "indexing"
            self.db.commit()

            # Vector Index
            vector_index_service.upsert_chunks(kb_id, source_id, db_chunks)

            # Graph Index
            graph_index_service.upsert_chunks(kb_id, source_id, db_chunks)

            # Lexical Index
            lexical_index_service.upsert_chunks(kb_id, source_id, db_chunks)

            # Mark completed
            source.status = "completed"
            source.error_message = None
            self.db.commit()

            # Update Knowledge Base status
            kb = self.db.query(KnowledgeBaseModel).filter(KnowledgeBaseModel.id == kb_id).first()
            if kb:
                kb.status = "ready"
                self.db.commit()

            return {"source_id": source_id, "status": "completed", "chunk_count": len(db_chunks)}

        except Exception as e:
            source.status = "failed"
            source.error_message = str(e)
            self.db.commit()
            raise e

    def process_knowledge_base(self, kb_id: str, job_id: Optional[str] = None) -> Dict[str, Any]:
        sources = self.db.query(SourceModel).filter(SourceModel.knowledge_base_id == kb_id).all()
        job = None
        if job_id:
            job = self.db.query(IngestionJobModel).filter(IngestionJobModel.id == job_id).first()

        total = len(sources)
        processed = 0
        failed = 0
        errors = []

        if job:
            job.total_sources = total
            job.status = "processing"
            self.db.commit()

        for s in sources:
            try:
                self.process_source(s.id)
                processed += 1
            except Exception as e:
                failed += 1
                errors.append(f"{s.source_name}: {str(e)}")

            if job:
                job.processed_sources = processed
                job.failed_sources = failed
                self.db.commit()

        if job:
            if failed == 0:
                job.status = "completed"
            elif processed > 0:
                job.status = "partially_failed"
                job.error_message = "; ".join(errors)
            else:
                job.status = "failed"
                job.error_message = "; ".join(errors)
            self.db.commit()

        return {
            "knowledge_base_id": kb_id,
            "total_sources": total,
            "processed_sources": processed,
            "failed_sources": failed,
            "errors": errors,
        }
