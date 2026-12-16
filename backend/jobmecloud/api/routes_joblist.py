from datetime import date, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import func, or_
from sqlmodel import Session, select

from jobmecloud.db.models import (
    ActivityLog,
    Contact,
    CustomValue,
    FollowUp,
    Interview,
    InterviewPrep,
    Job,
    RunJob,
)
from jobmecloud.jobs import views
from jobmecloud.jobs.tracking import utc_date

router = APIRouter()

MISSING_COPY = "No job with that id"
ACTIVITY_DAYS = 60  # the longest range the Jobs page slider offers


def _pairs(raw: list[str] | None) -> list[tuple[int, str]]:
    """`cf=<field id>:<value>` filters; a malformed one is ignored."""
    out = []
    for item in raw or []:
        head, sep, value = item.partition(":")
        if sep and head.strip().isdigit():
            out.append((int(head), value))
    return out


@router.get("/jobs")
def list_jobs(
    request: Request,
    status: Annotated[list[str] | None, Query()] = None,
    min_score: Annotated[int | None, Query(ge=0, le=100)] = None,
    max_score: Annotated[int | None, Query(ge=0, le=100)] = None,
    q: str | None = None,
    source: str | None = None,
    from_: Annotated[date | None, Query(alias="from")] = None,
    to_: Annotated[date | None, Query(alias="to")] = None,
    flag: str | None = None,
    has_followup: bool | None = None,
    sort: Annotated[str, Query(pattern=r"^(first_seen|match|employer|status|applied|field:\d+)$")] = "first_seen",
    fields: Annotated[list[int] | None, Query()] = None,
    cf: Annotated[list[str] | None, Query()] = None,
    dir: Literal["asc", "desc"] | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    direction = dir or ("asc" if sort == "employer" else "desc")
    with Session(request.app.state.engine) as session:
        total, rows = views.list_jobs(
            session, status=status, min_score=min_score, max_score=max_score, q=q, source=source, from_=from_, to_=to_,
            flag=flag, has_followup=has_followup, sort=sort, direction=direction, limit=limit,
            offset=offset, fields=fields, cf=_pairs(cf))
        return {"total": total, "rows": rows}


@router.get("/jobs/facets")
def facets(request: Request) -> dict:
    with Session(request.app.state.engine) as session:
        sources = session.exec(select(Job.source).where(Job.source.is_not(None)).distinct()).all()
        counts = session.exec(select(Job.status, func.count()).group_by(Job.status)).all()
    return {"sources": sorted((s for s in sources if s), key=lambda s: (s.lower(), s)),
            "statuses": {status: n for status, n in counts}}


@router.get("/jobs/activity")
def activity(request: Request) -> dict:
    """Applications and rejections per day for the last 60 days. A rejection with no recorded date is counted apart."""
    end = request.app.state.today()
    counts = {end - timedelta(days=n): {"applied": 0, "rejected": 0} for n in reversed(range(ACTIVITY_DAYS))}
    undated = 0
    with Session(request.app.state.engine) as session:
        rows = session.exec(select(Job.status, Job.applied_at, Job.outcome_at).where(
            or_(Job.applied_at.is_not(None), Job.status == "Rejected"))).all()
    for status, applied_at, outcome_at in rows:
        applied = utc_date(applied_at)
        if applied in counts:
            counts[applied]["applied"] += 1
        if status != "Rejected":
            continue
        if outcome_at is None:
            undated += 1
        elif utc_date(outcome_at) in counts:
            counts[utc_date(outcome_at)]["rejected"] += 1
    return {"days": [{"date": d.isoformat(), **c} for d, c in counts.items()], "undated_rejections": undated}


@router.get("/jobs/{job_id}")
def job_detail(job_id: int, request: Request) -> dict:
    with Session(request.app.state.engine) as session:
        job = session.get(Job, job_id)
        if job is None:
            raise HTTPException(404, MISSING_COPY)
        return views.job_detail(session, job, request.app.state.today())


@router.delete("/jobs/{job_id}", status_code=204)
def delete_job(job_id: int, request: Request) -> None:
    """Remove a job and what hangs off it. Contacts are kept (just unlinked); the job's document files are left on disk."""
    with Session(request.app.state.engine) as session:
        job = session.get(Job, job_id)
        if job is None:
            raise HTTPException(404, MISSING_COPY)
        for model in (RunJob, Interview, InterviewPrep, CustomValue, FollowUp, ActivityLog):
            for row in session.exec(select(model).where(model.job_id == job_id)).all():
                session.delete(row)
        for contact in session.exec(select(Contact).where(Contact.job_id == job_id)).all():
            contact.job_id = None
            session.add(contact)
        for repost in session.exec(select(Job).where(Job.repost_of_id == job_id)).all():
            repost.repost_of_id = None
            session.add(repost)
        session.flush()
        session.delete(job)
        session.commit()
