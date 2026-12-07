"""Run one queued Interview Prep: choose the resume, ask the AI, and mark the run ready or failed."""

import logging
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from sqlmodel import Session

from jobmecloud.config.settings import ProviderConfig, load_settings
from jobmecloud.db.models import Job
from jobmecloud.llm.connection import friendly_message
from jobmecloud.llm.errors import ProviderError
from jobmecloud.llm.pricing import CostTracker
from jobmecloud.llm.steps import StepNotConfiguredError, provider_for_step
from jobmecloud.llm.types import Provider
from jobmecloud.prep.generate import PrepInputError, generate_prep
from jobmecloud.prep.resume_source import FoundResume, find_cover_letter, find_resume
from jobmecloud.prep.store import fail_run, finish_run, get_run
from jobmecloud.resumes import context as resume_context
from jobmecloud.resumes.store import default_entry

log = logging.getLogger(__name__)
NO_RESUME_COPY = "No resume found. Upload one to continue."


def build_context(job: Job | None, text: str) -> str:
    """What the AI is told about the job: its description, then your notes on it (a posting saved there counts), then
    anything pasted. Empty when there is nothing to prepare from."""
    body = []
    if job is not None and (job.description or "").strip():
        body.append(job.description.strip())
    if job is not None and (job.notes or "").strip():
        body.append(f"Your notes on this job:\n{job.notes.strip()}")
    if text.strip():
        body.append(("Extra notes from the candidate:\n" if job is not None else "") + text.strip())
    if job is not None and body:
        body[0] = f"Title: {job.title}\nCompany: {job.employer}\n{body[0]}"
    return "\n\n".join(body)


def _find(data_dir: Path, job: Job | None, resume_id: str | None, provider: Provider, model: str,
          costs: CostTracker) -> FoundResume | None:
    def pick() -> str | None:
        entry = default_entry(data_dir)
        try:
            chosen = resume_context.pick_resume(provider, model, job, resume_context.ready_cards(data_dir),
                                                entry.id if entry else None, costs)
        except ProviderError:
            return None
        return chosen.resume_id if chosen else None

    return find_resume(data_dir, job, resume_id=resume_id, pick=pick if job is not None else None)


def execute_prep(data_dir: Path, engine, run_id: int, provider_builder: Callable[[ProviderConfig], Provider],
                 now: datetime, scrub: Callable[[str], str] = lambda text: text) -> None:
    """Never raises: any failure is saved on the run, so the page can show it."""
    with Session(engine) as session:
        run = get_run(session, run_id)
        if run is None or run.status != "generating":
            return  # a repeated delivery of the same event
        try:
            settings = load_settings(data_dir)
            provider, model = provider_for_step(settings, "tailor", provider_builder)
            costs = CostTracker(settings.prices, settings.caps.max_spend_per_run_usd)
            job = session.get(Job, run.job_id) if run.job_id is not None else None
            found = (FoundResume(run.resume_text, run.resume_label, "uploaded") if run.resume_text
                     else _find(data_dir, job, run.resume_id, provider, model, costs))
            if found is None:
                fail_run(session, run_id, NO_RESUME_COPY)
                return
            cover = (FoundResume(run.cover_text, run.cover_label, "uploaded") if run.cover_text
                     else find_cover_letter(data_dir, job))
            content = generate_prep(provider, model, context=run.context_text or "", resume_text=found.text,
                                    cover_text=cover.text if cover else "", costs=costs)
            finish_run(session, run_id, content=content, resume_label=found.label, resume_source=found.source,
                       model=model, cost_usd=costs.cost, cover_label=cover.label if cover else "")
        except (PrepInputError, StepNotConfiguredError) as e:
            fail_run(session, run_id, str(e))
        except Exception as e:
            log.exception("Interview prep failed")
            fail_run(session, run_id, scrub(friendly_message(e)))
