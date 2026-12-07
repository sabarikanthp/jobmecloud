from datetime import datetime, timezone

from fastapi import APIRouter, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from sqlmodel import Session

from jobmecloud.api.uploads import read_upload
from jobmecloud.config.settings import load_settings
from jobmecloud.db.models import InterviewPrep, Job
from jobmecloud.importers.text import ImportFileError, extract_text
from jobmecloud.llm.connection import friendly_message
from jobmecloud.llm.errors import ProviderError
from jobmecloud.llm.pricing import CostTracker
from jobmecloud.llm.steps import StepNotConfiguredError, provider_for_step
from jobmecloud.prep.generate import EMPTY_COPY, PrepInputError, generate_prep
from jobmecloud.prep.resume_source import FoundResume, find_resume
from jobmecloud.prep.store import get_run, list_runs, save_run
from jobmecloud.resumes import context as resume_context
from jobmecloud.resumes.store import default_entry

router = APIRouter()

MISSING_JOB_COPY = "No job with that id"
MISSING_RUN_COPY = "No prep run with that id"
NO_RESUME_COPY = "No resume found. Upload one to continue."


def _job(session: Session, job_id: int) -> Job:
    job = session.get(Job, job_id)
    if job is None:
        raise HTTPException(404, MISSING_JOB_COPY)
    return job


def _summary(run: InterviewPrep) -> dict:
    return {"id": run.id, "created_at": run.created_at, "resume_label": run.resume_label,
            "resume_source": run.resume_source}


def _context(job: Job | None, text: str) -> str:
    parts = []
    if job is not None:
        parts.append(f"Title: {job.title}\nCompany: {job.employer}\n{(job.description or '').strip()}".strip()
                     if (job.description or "").strip() else "")
    if text.strip():
        parts.append(("Extra notes from the candidate:\n" if job is not None else "") + text.strip())
    return "\n\n".join(p for p in parts if p)


@router.get("/prep/resume-for/{job_id}")
def resume_for(job_id: int, request: Request) -> dict:
    with Session(request.app.state.engine) as session:
        job = _job(session, job_id)
        found = find_resume(request.app.state.data_dir, job, resume_id=None)
    return {"found": found is not None, "label": found.label if found else None,
            "source": found.source if found else None}


@router.get("/jobs/{job_id}/prep")
def runs_for_job(job_id: int, request: Request) -> list[dict]:
    with Session(request.app.state.engine) as session:
        _job(session, job_id)
        return [_summary(r) for r in list_runs(session, job_id)]


@router.get("/prep/{run_id}")
def open_run(run_id: int, request: Request) -> dict:
    with Session(request.app.state.engine) as session:
        run = get_run(session, run_id)
        if run is None:
            raise HTTPException(404, MISSING_RUN_COPY)
        return {**_summary(run), "content": run.content}


@router.post("/prep")
async def run_prep(
    request: Request,
    job_id: int | None = Form(None),
    text: str = Form(""),
    resume_id: str | None = Form(None),
    file: UploadFile | None = None,
) -> dict:
    state = request.app.state
    data_dir = state.data_dir
    with Session(state.engine) as session:
        job = _job(session, job_id) if job_id is not None else None
        context = _context(job, text)
    if not context.strip():
        raise HTTPException(400, EMPTY_COPY)
    try:
        settings = load_settings(data_dir)
        provider, model = provider_for_step(settings, "tailor", state.provider_builder)
        found: FoundResume | None = None
        if file is not None and file.filename:
            body = await read_upload(file)
            upload_text = await run_in_threadpool(extract_text, file.filename, body)
            if upload_text.strip():
                found = FoundResume(upload_text, file.filename, "uploaded")
    except (ImportFileError, StepNotConfiguredError) as e:
        raise HTTPException(400, str(e)) from None
    costs = CostTracker(settings.prices, settings.caps.max_spend_per_run_usd)
    if found is None:
        found = await run_in_threadpool(_find, data_dir, job, resume_id, provider, model, costs)
    if found is None:
        raise HTTPException(409, NO_RESUME_COPY)
    try:
        content = await run_in_threadpool(
            lambda: generate_prep(provider, model, context=context, resume_text=found.text, costs=costs))
    except PrepInputError as e:
        raise HTTPException(400, str(e)) from None
    except ProviderError as e:
        raise HTTPException(502, friendly_message(e)) from None
    now = datetime.now(timezone.utc)
    run_id = None
    if job_id is not None:
        with Session(state.engine) as session:
            run_id = save_run(session, job_id=job_id, resume_label=found.label, resume_source=found.source,
                              content=content, model=model, cost_usd=costs.cost, now=now).id
    return {"id": run_id, "created_at": now, "resume_label": found.label, "resume_source": found.source,
            "content": content}


def _find(data_dir, job, resume_id, provider, model, costs) -> FoundResume | None:
    def pick() -> str | None:
        cards = resume_context.ready_cards(data_dir)
        entry = default_entry(data_dir)
        try:
            chosen = resume_context.pick_resume(provider, model, job, cards, entry.id if entry else None, costs)
        except ProviderError:
            return None
        return chosen.resume_id if chosen else None

    return find_resume(data_dir, job, resume_id=resume_id, pick=pick if job is not None else None)
