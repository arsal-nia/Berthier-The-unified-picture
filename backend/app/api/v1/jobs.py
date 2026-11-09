from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.jobs.runner import job_runner
from app.schemas.job import IngestionJobResponse

router = APIRouter(prefix="/jobs", tags=["Jobs"])

@router.get("/{job_id}", response_model=IngestionJobResponse)
def get_job_status(job_id: str, db: Session = Depends(get_db)):
    job = job_runner.get_job(db, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Ingestion job not found.")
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
