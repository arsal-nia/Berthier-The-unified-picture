import os
import shutil
from typing import List, Optional
from fastapi import UploadFile, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.core.config import settings
from app.core.security import sanitize_filename, validate_file_extension, validate_url_for_ssrf, MAX_FILE_SIZE_BYTES
from app.database.models import SourceModel, ChunkModel, KnowledgeBaseModel, generate_id
from app.schemas.source import SourceResponse

class SourceService:
    def __init__(self, db: Session):
        self.db = db

    def add_file_source(self, kb_id: str, file: UploadFile) -> SourceModel:
        # Check Knowledge Base exists
        kb = self.db.query(KnowledgeBaseModel).filter(KnowledgeBaseModel.id == kb_id).first()
        if not kb:
            raise HTTPException(status_code=404, detail="Knowledge base not found.")

        ext = validate_file_extension(file.filename)
        clean_name = sanitize_filename(file.filename)
        source_id = generate_id("src")
        stored_filename = f"{source_id}_{clean_name}"
        dest_path = settings.ORIGINALS_DIR / stored_filename

        # Write file with size validation
        size = 0
        with open(dest_path, "wb") as f:
            while chunk := file.file.read(1024 * 64):
                size += len(chunk)
                if size > MAX_FILE_SIZE_BYTES:
                    os.remove(dest_path)
                    raise HTTPException(status_code=400, detail="File size exceeds maximum allowed 50MB.")
                f.write(chunk)

        source = SourceModel(
            id=source_id,
            knowledge_base_id=kb_id,
            source_type="document",
            source_name=file.filename,
            source_uri=str(dest_path),
            status="pending",
            metadata_dict={"file_size": size, "extension": ext, "original_filename": file.filename},
        )
        self.db.add(source)
        self.db.commit()
        self.db.refresh(source)
        return source

    def add_url_source(self, kb_id: str, url: str) -> SourceModel:
        kb = self.db.query(KnowledgeBaseModel).filter(KnowledgeBaseModel.id == kb_id).first()
        if not kb:
            raise HTTPException(status_code=404, detail="Knowledge base not found.")

        validated_url = validate_url_for_ssrf(url)
        source_id = generate_id("src")

        source = SourceModel(
            id=source_id,
            knowledge_base_id=kb_id,
            source_type="website",
            source_name=validated_url,
            source_uri=validated_url,
            status="pending",
            metadata_dict={"target_url": validated_url},
        )
        self.db.add(source)
        self.db.commit()
        self.db.refresh(source)
        return source

    def add_youtube_source(self, kb_id: str, url: str) -> SourceModel:
        kb = self.db.query(KnowledgeBaseModel).filter(KnowledgeBaseModel.id == kb_id).first()
        if not kb:
            raise HTTPException(status_code=404, detail="Knowledge base not found.")

        validated_url = validate_url_for_ssrf(url)
        source_id = generate_id("src")

        source = SourceModel(
            id=source_id,
            knowledge_base_id=kb_id,
            source_type="youtube",
            source_name=validated_url,
            source_uri=validated_url,
            status="pending",
            metadata_dict={"youtube_url": validated_url},
        )
        self.db.add(source)
        self.db.commit()
        self.db.refresh(source)
        return source

    def list_sources(self, kb_id: str) -> List[SourceResponse]:
        sources = self.db.query(SourceModel).filter(SourceModel.knowledge_base_id == kb_id).order_by(SourceModel.created_at.desc()).all()
        results = []
        for s in sources:
            chunk_count = self.db.query(func.count(ChunkModel.id)).filter(ChunkModel.source_id == s.id).scalar() or 0
            results.append(SourceResponse(
                id=s.id,
                knowledge_base_id=s.knowledge_base_id,
                source_type=s.source_type,
                source_name=s.source_name,
                source_uri=s.source_uri,
                status=s.status,
                content_hash=s.content_hash,
                chunk_count=chunk_count,
                error_message=s.error_message,
                metadata_json=s.metadata_dict,
                created_at=s.created_at,
                updated_at=s.updated_at,
            ))
        return results

    def get_source(self, source_id: str) -> Optional[SourceResponse]:
        s = self.db.query(SourceModel).filter(SourceModel.id == source_id).first()
        if not s:
            return None
        chunk_count = self.db.query(func.count(ChunkModel.id)).filter(ChunkModel.source_id == s.id).scalar() or 0
        return SourceResponse(
            id=s.id,
            knowledge_base_id=s.knowledge_base_id,
            source_type=s.source_type,
            source_name=s.source_name,
            source_uri=s.source_uri,
            status=s.status,
            content_hash=s.content_hash,
            chunk_count=chunk_count,
            error_message=s.error_message,
            metadata_json=s.metadata_dict,
            created_at=s.created_at,
            updated_at=s.updated_at,
        )

    def delete_source(self, source_id: str) -> bool:
        s = self.db.query(SourceModel).filter(SourceModel.id == source_id).first()
        if not s:
            return False

        kb_id = s.knowledge_base_id
        # Delete file if document
        if s.source_type == "document" and os.path.exists(s.source_uri):
            try:
                os.remove(s.source_uri)
            except Exception:
                pass

        # Cascade DB delete removes chunks
        self.db.delete(s)
        self.db.commit()

        # Invalidate indexes for this source
        try:
            from app.indexing.vector_index import vector_index_service
            from app.indexing.graph_index import graph_index_service
            from app.indexing.lexical_index import lexical_index_service
            vector_index_service.delete_source(kb_id, source_id)
            graph_index_service.delete_source(kb_id, source_id)
            lexical_index_service.delete_source(kb_id, source_id)
        except Exception:
            pass

        return True
