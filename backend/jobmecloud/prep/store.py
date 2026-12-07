"""Interview Prep runs: queued, then finished or failed, and the newest few kept."""

from datetime import datetime, timedelta, timezone

from sqlmodel import Session, col, select

from jobmecloud.db.models import InterviewPrep

KEEP_RUNS = 10  # per job
KEEP_PASTE_RUNS = 20  # runs with no job, never listed
TIMEOUT = timedelta(minutes=6)  # a little over the worker's own 5-minute limit
TIMED_OUT_COPY = "Preparing timed out. Please try again."


def _newest_first(job_id: int | None):
    where = InterviewPrep.job_id.is_(None) if job_id is None else InterviewPrep.job_id == job_id
    return select(InterviewPrep).where(where).order_by(col(InterviewPrep.created_at).desc(), col(InterviewPrep.id).desc())


def list_runs(session: Session, job_id: int | None) -> list[InterviewPrep]:
    return list(session.exec(_newest_first(job_id)))


def get_run(session: Session, run_id: int) -> InterviewPrep | None:
    return session.get(InterviewPrep, run_id)


def create_run(session: Session, *, job_id: int | None, resume_id: str | None, resume_label: str, resume_source: str,
               context_text: str, resume_text: str | None, now: datetime, cover_text: str | None = None,
               cover_label: str = "") -> InterviewPrep:
    run = InterviewPrep(job_id=job_id, created_at=now, resume_id=resume_id, resume_label=resume_label,
                        resume_source=resume_source, context_text=context_text, resume_text=resume_text,
                        cover_text=cover_text, cover_label=cover_label)
    session.add(run)
    session.commit()
    keep = KEEP_RUNS if job_id is not None else KEEP_PASTE_RUNS
    for old in list_runs(session, job_id)[keep:]:
        session.delete(old)
    session.commit()
    session.refresh(run)
    return run


def finish_run(session: Session, run_id: int, *, content: dict, resume_label: str, resume_source: str, model: str,
               cost_usd: float, cover_label: str = "") -> InterviewPrep:
    run = session.get(InterviewPrep, run_id)
    run.status, run.error, run.content = "ready", None, content
    run.resume_label, run.resume_source, run.model, run.cost_usd = resume_label, resume_source, model, cost_usd
    run.cover_label = cover_label
    run.context_text = run.resume_text = run.cover_text = None
    session.add(run)
    session.commit()
    session.refresh(run)
    return run


def fail_run(session: Session, run_id: int, error: str) -> InterviewPrep:
    run = session.get(InterviewPrep, run_id)
    run.status, run.error = "error", error
    run.context_text = run.resume_text = run.cover_text = None
    session.add(run)
    session.commit()
    session.refresh(run)
    return run


def expire_if_stale(session: Session, run: InterviewPrep, now: datetime) -> InterviewPrep:
    """A run still generating long after it started has lost its worker: say so instead of waiting forever."""
    started = run.created_at if run.created_at.tzinfo else run.created_at.replace(tzinfo=timezone.utc)
    if run.status == "generating" and now - started > TIMEOUT:
        return fail_run(session, run.id, TIMED_OUT_COPY)
    return run
