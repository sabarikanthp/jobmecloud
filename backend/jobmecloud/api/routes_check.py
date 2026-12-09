from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from sqlmodel import Session

from jobmecloud.config.profile import load_resume, load_search, load_user
from jobmecloud.config.settings import load_settings
from jobmecloud.db.models import Job
from jobmecloud.jobs.check import (
    CheckError, add_description, discover_description, fit_job, model_choices, preview_fit, read_job,
)
from jobmecloud.jobs.tracking import allowed_next
from jobmecloud.llm.connection import friendly_message
from jobmecloud.llm.errors import ProviderError
from jobmecloud.llm.steps import StepNotConfiguredError, provider_for_step

router = APIRouter()


class CheckIn(BaseModel):
    input: str = ""


def summary(job) -> dict:
    return {"id": job.id, "employer": job.employer, "title": job.title, "status": job.status,
            "match_score": job.match_score, "apply_url": job.apply_url, "allowed_next": allowed_next(job)}


@router.post("/jobs/check")
def check_job(body: CheckIn, request: Request) -> dict:
    state = request.app.state
    settings = load_settings(state.data_dir)
    try:
        provider, model = provider_for_step(settings, "extract", state.provider_builder)
    except StepNotConfiguredError as e:
        raise HTTPException(400, str(e))
    today = state.today()
    now = datetime.combine(today, datetime.now().time()).astimezone().astimezone(timezone.utc)
    with Session(state.engine) as session:
        try:
            result = read_job(
                session, raw=body.input, provider=provider, model=model, fetch=state.check_fetch,
                profile=load_search(state.data_dir), today=today, now=now, prices=settings.prices,
                cap=settings.caps.max_spend_per_run_usd,
            )
        except CheckError as e:
            raise HTTPException(e.status, e.message)
        except ProviderError as e:
            raise HTTPException(502, friendly_message(e))
        return {"status": result["status"], "truncated": result["truncated"], "job": summary(result["job"])}


@router.get("/jobs/check/models")
def check_models(request: Request) -> dict:
    return {"choices": model_choices(load_settings(request.app.state.data_dir))}


class FitIn(BaseModel):
    model: str = "score"


class PreviewIn(BaseModel):
    input: str = ""  # the posting's text, or a link to it
    model: str | None = None  # an AI choice id from GET /jobs/check/models; default is the scoring AI


@router.post("/jobs/preview-fit")
def preview(body: PreviewIn, request: Request) -> dict:
    """Judge a posting's fit with reasons without adding it to JobMe: nothing is saved."""
    state = request.app.state
    settings = load_settings(state.data_dir)
    choices = model_choices(settings)
    step = body.model or (choices[0]["id"] if choices else "score")
    try:
        result = preview_fit(
            raw=body.input, step=step, settings=settings, builder=state.provider_builder, fetch=state.check_fetch,
            profile=load_search(state.data_dir), resume=load_resume(state.data_dir), user=load_user(state.data_dir),
            today=state.today(),
        )
    except CheckError as e:
        raise HTTPException(e.status, e.message)
    except StepNotConfiguredError as e:
        raise HTTPException(400, str(e))
    except ProviderError as e:
        raise HTTPException(502, friendly_message(e))
    p = result.posting
    return {
        "saved": False, "posting_open": result.open, "truncated": result.truncated,
        "posting": {"employer": p.employer, "title": p.title, "location": p.location, "work_mode": p.work_mode,
                    "pay_min": p.pay_min, "pay_max": p.pay_max, "requisition_id": p.requisition_id},
        "fit": _fit_dict(result.fit, settings),
    }


def _fit_dict(result, settings) -> dict:
    return {
        "score": result.score, "cutoff": settings.match_cutoff,
        "above_cutoff": result.score >= settings.match_cutoff, "reasons": result.reasons,
        "gaps": result.gaps, "warnings": result.warnings, "rules": result.rules,
        "model": result.model, "cost_usd": round(result.cost, 4),
    }


def _fit_reply(job: Job, result, settings) -> dict:
    return {
        "fit": _fit_dict(result, settings),
        "job": {"id": job.id, "status": job.status, "allowed_next": allowed_next(job),
                "match_score": job.match_score},
    }


@router.post("/jobs/{job_id}/evaluate")
def evaluate(job_id: int, request: Request, body: FitIn | None = None) -> dict:
    """Find the job's posting by itself (saved text, its link, links or text in its notes), then judge the fit."""
    state = request.app.state
    settings = load_settings(state.data_dir)
    choices = model_choices(settings)
    step = (body.model if body and "model" in body.model_fields_set else None) or (choices[0]["id"] if choices else "score")
    today = state.today()
    now = datetime.combine(today, datetime.now().time()).astimezone().astimezone(timezone.utc)
    try:
        provider, model = provider_for_step(settings, "extract", state.provider_builder)
    except StepNotConfiguredError as e:
        raise HTTPException(400, str(e))
    with Session(state.engine) as session:
        job = session.get(Job, job_id)
        if job is None:
            raise HTTPException(404, "That job was not found.")
        try:
            source = discover_description(session, job, provider=provider, model=model, prices=settings.prices,
                                          cap=settings.caps.max_spend_per_run_usd, now=now, fetch=state.check_fetch)
            result = fit_job(
                session, job, step=step, settings=settings, builder=state.provider_builder,
                profile=load_search(state.data_dir), resume=load_resume(state.data_dir), today=today, now=now,
                user=load_user(state.data_dir),
            )
        except CheckError as e:
            raise HTTPException(e.status, e.message)
        except StepNotConfiguredError as e:
            raise HTTPException(400, str(e))
        except ProviderError as e:
            raise HTTPException(502, friendly_message(e))
        return {**_fit_reply(job, result, settings), "read_from": source}


@router.post("/jobs/{job_id}/fit")
def fit(job_id: int, body: FitIn, request: Request) -> dict:
    state = request.app.state
    settings = load_settings(state.data_dir)
    today = state.today()
    now = datetime.combine(today, datetime.now().time()).astimezone().astimezone(timezone.utc)
    with Session(state.engine) as session:
        job = session.get(Job, job_id)
        if job is None:
            raise HTTPException(404, "That job was not found.")
        try:
            result = fit_job(
                session, job, step=body.model, settings=settings, builder=state.provider_builder,
                profile=load_search(state.data_dir), resume=load_resume(state.data_dir), today=today, now=now,
                user=load_user(state.data_dir),
            )
        except CheckError as e:
            raise HTTPException(e.status, e.message)
        except StepNotConfiguredError as e:
            raise HTTPException(400, str(e))
        except ProviderError as e:
            raise HTTPException(502, friendly_message(e))
        return _fit_reply(job, result, settings)


class DescriptionIn(BaseModel):
    text: str = ""  # the job's text, or a single link to read it from
    use_job_link: bool = False  # read the link the job already has


@router.post("/jobs/{job_id}/description")
def description(job_id: int, body: DescriptionIn, request: Request) -> dict:
    """Paste the job description (or a link to it) for a job, then judge it with POST /jobs/{id}/fit."""
    state = request.app.state
    settings = load_settings(state.data_dir)
    try:
        provider, model = provider_for_step(settings, "extract", state.provider_builder)
    except StepNotConfiguredError as e:
        raise HTTPException(400, str(e))
    now = datetime.now(timezone.utc)
    with Session(state.engine) as session:
        job = session.get(Job, job_id)
        if job is None:
            raise HTTPException(404, "That job was not found.")
        try:
            result = add_description(session, job, text=body.text, provider=provider, model=model,
                                     prices=settings.prices, cap=settings.caps.max_spend_per_run_usd, now=now,
                                     fetch=state.check_fetch, use_job_link=body.use_job_link)
        except CheckError as e:
            raise HTTPException(e.status, e.message)
        session.refresh(job)
        return {"details_read": result.details_read, "message": result.message, "truncated": result.truncated,
                "job": {"id": job.id, "status": job.status, "allowed_next": allowed_next(job)}}
