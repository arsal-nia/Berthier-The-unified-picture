import threading
from typing import Optional
from sqlalchemy.orm import Session
from app.database.session import SessionLocal
from app.database.models import IngestionJobModel, generate_id
from app.ingestion.pipeline import IngestionPipeline

class JobRunner:
    def create_ingestion_job(self, db: Session, kb_id: str) -> IngestionJobModel:
        job = IngestionJobModel(
            knowledge_base_id=kb_id,
            status="pending",
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        return job

    def run_ingestion_in_background(self, kb_id: str, job_id: str):
        thread = threading.Thread(target=self._worker, args=(kb_id, job_id), daemon=True)
        thread.start()

    def _worker(self, kb_id: str, job_id: str):
        db = SessionLocal()
        try:
            pipeline = IngestionPipeline(db)
            pipeline.process_knowledge_base(kb_id, job_id=job_id)
        except Exception as e:
            job = db.query(IngestionJobModel).filter(IngestionJobModel.id == job_id).first()
            if job:
                job.status = "failed"
                job.error_message = str(e)
                db.commit()
        finally:
            db.close()

    def get_job(self, db: Session, job_id: str) -> Optional[IngestionJobModel]:
        return db.query(IngestionJobModel).filter(IngestionJobModel.id == job_id).first()

job_runner = JobRunner()
