import json
from datetime import datetime, timezone

from docx_fixtures import make_resume_docx
from fakes import FakeProvider, add_job, ready_profile
from sqlmodel import Session

from jobmecloud.db.models import Job
from jobmecloud.llm.errors import ProviderAuthError
from jobmecloud.prep.service import NO_RESUME_COPY, build_context, execute_prep
from jobmecloud.prep.store import create_run, get_run

REPLY = json.dumps({
    "questions": [{"question": "Q1", "why_asked": "w", "answer": "Built X"}],
    "gaps": [], "ask_them": [{"question": "Team?", "why": "y"}],
})
NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)


def queue(session, job_id, text="", resume_text=None, resume_id=None, cover_text=None):
    job = session.get(Job, job_id) if job_id else None
    return create_run(session, job_id=job_id, resume_id=resume_id, resume_label="Main", resume_source="default",
                      context_text=build_context(job, text), resume_text=resume_text, now=NOW, cover_text=cover_text,
                      cover_label="letter.docx" if cover_text else "")


def execute(data_dir, engine, run_id, provider, scrub=None):
    kw = {"scrub": scrub} if scrub else {}
    execute_prep(data_dir, engine, run_id, lambda cfg: provider, NOW, **kw)


def test_build_context_joins_the_job_and_extra_notes():
    job = Job(employer="Acme", title="Eng", origin="manual", first_seen_at=NOW, status="New", description="Build it")
    assert build_context(job, "") == "Title: Eng\nCompany: Acme\nBuild it"
    assert build_context(job, "ask about Kafka").endswith("Extra notes from the candidate:\nask about Kafka")
    assert build_context(None, "  notes ") == "notes"
    job.description = None
    assert build_context(job, "") == ""


def test_build_context_uses_the_jobs_notes_when_there_is_no_description():
    job = Job(employer="Acme", title="Eng", origin="manual", first_seen_at=NOW, status="New", description=None,
              notes="2026-12-01: POSTING TEXT (company site): Build pipelines in Python.")
    context = build_context(job, "")
    assert context.startswith("Title: Eng\nCompany: Acme") and "Build pipelines in Python." in context


def test_build_context_puts_the_description_before_the_notes():
    job = Job(employer="Acme", title="Eng", origin="manual", first_seen_at=NOW, status="New", description="THE POSTING",
              notes="recruiter is Priya")
    context = build_context(job, "")
    assert context.index("THE POSTING") < context.index("recruiter is Priya")
    assert "Your notes on this job:" in context


def test_a_queued_run_becomes_ready_and_drops_its_held_text(data_dir, engine, session):
    ready_profile(data_dir)
    run = queue(session, add_job(engine))
    execute(data_dir, engine, run.id, FakeProvider(replies=[REPLY]))
    session.expire_all()
    done = get_run(session, run.id)
    assert done.status == "ready" and done.content["questions"][0]["answer"] == "Built X"
    assert done.context_text is None and done.resume_label == "Main" and done.resume_source == "default"


def test_an_uploaded_resume_is_used_as_is(data_dir, engine, session):
    ready_profile(data_dir)
    provider = FakeProvider(replies=[REPLY])
    run = queue(session, add_job(engine), resume_text="UPLOADED RESUME BODY")
    execute(data_dir, engine, run.id, provider)
    assert "UPLOADED RESUME BODY" in json.dumps(provider.calls[0]["messages"])
    session.expire_all()
    assert get_run(session, run.id).resume_text is None


def test_a_chosen_library_resume_is_used(data_dir, engine, session):
    ready_profile(data_dir)
    provider = FakeProvider(replies=[REPLY])
    from jobmecloud.resumes.store import load_index
    chosen = load_index(data_dir).resumes[0]
    run = queue(session, add_job(engine), resume_id=chosen.id)
    execute(data_dir, engine, run.id, provider)
    session.expire_all()
    assert get_run(session, run.id).resume_label == chosen.name and "Jordan Example" in json.dumps(provider.calls[0]["messages"])


def test_the_job_folder_resume_wins(data_dir, engine, session):
    ready_profile(data_dir)
    job = add_job(engine)
    folder = data_dir / "applications" / "x"
    folder.mkdir(parents=True)
    (folder / "resume.txt").write_bytes(b"FOLDER RESUME")
    with Session(engine) as s:
        j = s.get(Job, job)
        j.docs_folder = str(folder)
        s.add(j)
        s.commit()
    provider = FakeProvider(replies=[REPLY])
    run = queue(session, job)
    execute(data_dir, engine, run.id, provider)
    session.expire_all()
    assert get_run(session, run.id).resume_source == "job_folder" and "FOLDER RESUME" in json.dumps(provider.calls[0]["messages"])


def test_no_resume_fails_the_run_with_a_plain_message(data_dir, engine, session):
    from fakes import setup_profile
    setup_profile(data_dir)  # no resume in the library
    run = queue(session, add_job(engine))
    provider = FakeProvider(replies=[REPLY])
    execute(data_dir, engine, run.id, provider)
    session.expire_all()
    assert get_run(session, run.id).status == "error" and get_run(session, run.id).error == NO_RESUME_COPY
    assert provider.calls == []


def test_a_provider_error_fails_the_run_and_saves_no_content(data_dir, engine, session):
    ready_profile(data_dir)
    run = queue(session, add_job(engine))
    execute(data_dir, engine, run.id, FakeProvider(raises=ProviderAuthError("bad key")))
    session.expire_all()
    failed = get_run(session, run.id)
    assert failed.status == "error" and failed.error and not failed.content


def test_an_unexpected_error_is_scrubbed_before_it_is_saved(data_dir, engine, session):
    ready_profile(data_dir)
    run = queue(session, add_job(engine))
    execute(data_dir, engine, run.id, FakeProvider(replies=[RuntimeError("failed for sk-SECRET-1")]),
            scrub=lambda text: text.replace("sk-SECRET-1", "[key]"))
    session.expire_all()
    assert "sk-SECRET-1" not in get_run(session, run.id).error


def test_a_run_that_is_not_generating_is_left_alone(data_dir, engine, session):
    ready_profile(data_dir)
    run = queue(session, add_job(engine))
    provider = FakeProvider(replies=[REPLY, REPLY])
    execute(data_dir, engine, run.id, provider)
    execute(data_dir, engine, run.id, provider)  # a repeated delivery of the same Lambda event
    assert len(provider.calls) == 1


def test_an_uploaded_cover_letter_is_used_and_cleared(data_dir, engine, session):
    ready_profile(data_dir)
    provider = FakeProvider(replies=[REPLY])
    run = queue(session, add_job(engine), cover_text="MY UPLOADED COVER LETTER")
    execute(data_dir, engine, run.id, provider)
    assert "MY UPLOADED COVER LETTER" in json.dumps(provider.calls[0]["messages"])
    session.expire_all()
    done = get_run(session, run.id)
    assert done.cover_text is None and done.cover_label == "letter.docx"


def test_the_job_folder_cover_letter_is_used_when_none_is_uploaded(data_dir, engine, session):
    ready_profile(data_dir)
    job = add_job(engine)
    folder = data_dir / "applications" / "x"
    folder.mkdir(parents=True)
    (folder / "cover-letter.md").write_bytes(b"FOLDER COVER LETTER")
    with Session(engine) as s:
        j = s.get(Job, job)
        j.docs_folder = str(folder)
        s.add(j)
        s.commit()
    provider = FakeProvider(replies=[REPLY])
    run = queue(session, job)
    execute(data_dir, engine, run.id, provider)
    session.expire_all()
    assert "FOLDER COVER LETTER" in json.dumps(provider.calls[0]["messages"])
    assert "cover-letter.md" in get_run(session, run.id).cover_label


def test_no_cover_letter_is_fine(data_dir, engine, session):
    ready_profile(data_dir)
    run = queue(session, add_job(engine))
    execute(data_dir, engine, run.id, FakeProvider(replies=[REPLY]))
    session.expire_all()
    assert get_run(session, run.id).status == "ready" and get_run(session, run.id).cover_label == ""
