from datetime import datetime, timezone

from fastapi import APIRouter, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from sqlmodel import Session

from jobmecloud.api.uploads import read_upload
from jobmecloud.config.settings import load_settings
from jobmecloud.db.models import InterviewPrep, Job
from jobmecloud.importers.text import ImportFileError, extract_text
from jobmecloud.llm.steps import StepNotConfiguredError, provider_for_step
from jobmecloud.prep.generate import EMPTY_COPY
from jobmecloud.prep.resume_source import FoundResume, find_cover_letter, find_resume
from jobmecloud.prep.service import NO_RESUME_COPY, build_context, execute_prep
from jobmecloud.prep.store import create_run, expire_if_stale, fail_run, get_run, list_runs

router = APIRouter()

MISSING_JOB_COPY = "No job with that id"
MISSING_RUN_COPY = "No prep run with that id"
START_FAILED_COPY = "Preparing could not be started. Please try again."
NO_JOB_TEXT_COPY = "This job has no description or notes yet. Add the posting to the job, or use Paste text."


def _job(session: Session, job_id: int) -> Job:
    job = session.get(Job, job_id)
    if job is None:
        raise HTTPException(404, MISSING_JOB_COPY)
    return job


def _summary(run: InterviewPrep) -> dict:
    return {"id": run.id, "job_id": run.job_id, "created_at": run.created_at, "status": run.status,
            "error": run.error, "resume_label": run.resume_label, "resume_source": run.resume_source,
            "cover_label": run.cover_label}


@router.get("/prep/resume-for/{job_id}")
def resume_for(job_id: int, request: Request) -> dict:
    with Session(request.app.state.engine) as session:
        job = _job(session, job_id)
        found = find_resume(request.app.state.data_dir, job, resume_id=None)
        cover = find_cover_letter(request.app.state.data_dir, job)
    return {"found": found is not None, "label": found.label if found else None,
            "source": found.source if found else None, "cover_label": cover.label if cover else None}


@router.get("/jobs/{job_id}/prep")
def runs_for_job(job_id: int, request: Request) -> list[dict]:
    now = datetime.now(timezone.utc)
    with Session(request.app.state.engine) as session:
        _job(session, job_id)
        return [_summary(expire_if_stale(session, r, now)) for r in list_runs(session, job_id)]


@router.get("/prep/{run_id}")
def open_run(run_id: int, request: Request) -> dict:
    with Session(request.app.state.engine) as session:
        run = get_run(session, run_id)
        if run is None:
            raise HTTPException(404, MISSING_RUN_COPY)
        run = expire_if_stale(session, run, datetime.now(timezone.utc))
        return {**_summary(run), "content": run.content or {}}


@router.post("/prep")
async def start_prep(
    request: Request,
    job_id: int | None = Form(None),
    text: str = Form(""),
    resume_id: str | None = Form(None),
    file: UploadFile | None = None,
    cover_file: UploadFile | None = None,
) -> JSONResponse:
    """Check what can be checked quickly, queue the run, and return its id. The page polls GET /prep/{id}."""
    state = request.app.state
    data_dir = state.data_dir
    with Session(state.engine) as session:
        job = _job(session, job_id) if job_id is not None else None
    context = build_context(job, text)
    if not context.strip():
        raise HTTPException(400, NO_JOB_TEXT_COPY if job is not None else EMPTY_COPY)
    try:
        provider_for_step(load_settings(data_dir), "tailor", state.provider_builder)  # fail early if no AI is set up
        found: FoundResume | None = None
        if file is not None and file.filename:
            upload_text = await run_in_threadpool(extract_text, file.filename, await read_upload(file))
            if upload_text.strip():
                found = FoundResume(upload_text, file.filename, "uploaded")
        cover: FoundResume | None = None
        if cover_file is not None and cover_file.filename:
            cover_text = await run_in_threadpool(extract_text, cover_file.filename, await read_upload(cover_file))
            if cover_text.strip():
                cover = FoundResume(cover_text, cover_file.filename, "uploaded")
    except (ImportFileError, StepNotConfiguredError) as e:
        raise HTTPException(400, str(e)) from None
    if found is None:  # the closest-match step happens in the worker; here only whether anything exists
        found = await run_in_threadpool(find_resume, data_dir, job, resume_id=resume_id)
    if found is None:
        raise HTTPException(409, NO_RESUME_COPY)
    now = datetime.now(timezone.utc)
    with Session(state.engine) as session:
        run_id = create_run(session, job_id=job_id, resume_id=resume_id or None, resume_label=found.label,
                            resume_source=found.source, context_text=context,
                            resume_text=found.text if found.source == "uploaded" else None, now=now,
                            cover_text=cover.text if cover else None, cover_label=cover.label if cover else "").id
    try:
        if state.dispatcher.synchronous_docs:  # tests and local use: finish inside the request
            await run_in_threadpool(execute_prep, data_dir, state.engine, run_id, state.provider_builder, now)
        else:
            state.dispatcher.start_prep(run_id)
    except Exception:
        with Session(state.engine) as session:
            fail_run(session, run_id, START_FAILED_COPY)
        raise HTTPException(502, START_FAILED_COPY) from None
    with Session(state.engine) as session:
        status = get_run(session, run_id).status
    return JSONResponse({"id": run_id, "status": status}, status_code=202 if status == "generating" else 200)
