"""Saved Interview Prep runs: the newest few per job."""

from datetime import datetime

from sqlmodel import Session, col, select

from jobmecloud.db.models import InterviewPrep

KEEP_RUNS = 10


def list_runs(session: Session, job_id: int) -> list[InterviewPrep]:
    query = select(InterviewPrep).where(InterviewPrep.job_id == job_id)
    return list(session.exec(query.order_by(col(InterviewPrep.created_at).desc(), col(InterviewPrep.id).desc())))


def get_run(session: Session, run_id: int) -> InterviewPrep | None:
    return session.get(InterviewPrep, run_id)


def save_run(session: Session, *, job_id: int, resume_label: str, resume_source: str, content: dict, model: str,
             cost_usd: float, now: datetime) -> InterviewPrep:
    run = InterviewPrep(job_id=job_id, created_at=now, resume_label=resume_label, resume_source=resume_source,
                        content=content, model=model, cost_usd=cost_usd)
    session.add(run)
    session.commit()
    for old in list_runs(session, job_id)[KEEP_RUNS:]:
        session.delete(old)
    session.commit()
    session.refresh(run)
    return run
