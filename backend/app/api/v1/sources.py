from typing import List
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, status
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.sources.service import SourceService
from app.jobs.runner import job_runner
from app.schemas.source import SourceResponse, SourceUrlCreate, SourceYoutubeCreate
from app.schemas.job import IngestionJobResponse

router = APIRouter(tags=["Sources & Ingestion"])

@router.post("/knowledge-bases/{kb_id}/sources/files", response_model=SourceResponse, status_code=status.HTTP_201_CREATED)
def upload_file_source(kb_id: str, file: UploadFile = File(...), db: Session = Depends(get_db)):
    svc = SourceService(db)
    source = svc.add_file_source(kb_id, file)
    res = svc.get_source(source.id)
    return res

@router.post("/knowledge-bases/{kb_id}/sources/url", response_model=SourceResponse, status_code=status.HTTP_201_CREATED)
def add_website_source(kb_id: str, data: SourceUrlCreate, db: Session = Depends(get_db)):
    svc = SourceService(db)
    source = svc.add_url_source(kb_id, data.url)
    res = svc.get_source(source.id)
    return res

@router.post("/knowledge-bases/{kb_id}/sources/youtube", response_model=SourceResponse, status_code=status.HTTP_201_CREATED)
def add_youtube_source(kb_id: str, data: SourceYoutubeCreate, db: Session = Depends(get_db)):
    svc = SourceService(db)
    source = svc.add_youtube_source(kb_id, data.url)
    res = svc.get_source(source.id)
    return res

@router.get("/knowledge-bases/{kb_id}/sources", response_model=List[SourceResponse])
def list_sources(kb_id: str, db: Session = Depends(get_db)):
    svc = SourceService(db)
    return svc.list_sources(kb_id)

@router.get("/sources/{source_id}", response_model=SourceResponse)
def get_source(source_id: str, db: Session = Depends(get_db)):
    svc = SourceService(db)
    res = svc.get_source(source_id)
    if not res:
        raise HTTPException(status_code=404, detail="Source not found.")
    return res

@router.delete("/sources/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_source(source_id: str, db: Session = Depends(get_db)):
    svc = SourceService(db)
    deleted = svc.delete_source(source_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Source not found.")
    return None

@router.post("/knowledge-bases/{kb_id}/ingestion-jobs", response_model=IngestionJobResponse)
def trigger_ingestion(kb_id: str, db: Session = Depends(get_db)):
    job = job_runner.create_ingestion_job(db, kb_id)
    job_runner.run_ingestion_in_background(kb_id, job.id)
    return IngestionJobResponse(
        job_id=job.id,
        knowledge_base_id=job.knowledge_base_id,
        status=job.status,
        total_sources=job.total_sources,
        processed_sources=job.processed_sources,
        failed_sources=job.failed_sources,
        error_message=job.error_message,
        details={},
        created_at=job.created_at,
        updated_at=job.updated_at,
    )
