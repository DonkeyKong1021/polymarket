"""Job status API."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from pm_platform.db import get_db
from pm_platform.db.models import Job

router = APIRouter()


@router.get("/{job_id}")
def get_job(job_id: int, db: Session = Depends(get_db)):
    """Get job status and result."""
    job = db.query(Job).get(job_id)
    if not job:
        return {"error": "Job not found"}
    return {
        "id": job.id,
        "type": job.job_type,
        "status": job.status,
        "params": job.params,
        "result": job.result,
        "error": job.error,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
    }


@router.get("/")
def list_jobs(limit: int = 20, db: Session = Depends(get_db)):
    """List recent jobs."""
    jobs = db.query(Job).order_by(Job.created_at.desc()).limit(limit).all()
    return [
        {
            "id": j.id,
            "type": j.job_type,
            "status": j.status,
            "created_at": j.created_at.isoformat() if j.created_at else None,
        }
        for j in jobs
    ]
