from datetime import datetime, timedelta, timezone

from fakes import add_job
from sqlalchemy import inspect

from jobmecloud.prep.store import (
    KEEP_PASTE_RUNS,
    KEEP_RUNS,
    TIMEOUT,
    create_run,
    expire_if_stale,
    fail_run,
    finish_run,
    get_run,
    list_runs,
)

T0 = datetime(2026, 12, 1, tzinfo=timezone.utc)
CONTENT = {"questions": [], "gaps": [], "ask_them": []}


def create(session, job_id, n=0, **kw):
    return create_run(session, job_id=job_id, resume_id=None, resume_label="Main", resume_source="default",
                      context_text="job text", resume_text=kw.pop("resume_text", None), now=T0 + timedelta(minutes=n),
                      cover_text=kw.pop("cover_text", None), cover_label=kw.pop("cover_label", ""))


def done(session, job_id, n=0, content=None):
    run = create(session, job_id, n)
    return finish_run(session, run.id, content=content or CONTENT, resume_label="Main", resume_source="default",
                      model="m", cost_usd=0.01)


def test_migrate_creates_the_prep_table(engine):
    assert "interviewprep" in inspect(engine).get_table_names()


def test_a_new_run_is_generating_and_holds_its_input(engine, session):
    run = create(session, add_job(engine), resume_text="RESUME")
    again = get_run(session, run.id)
    assert again.status == "generating" and again.context_text == "job text" and again.resume_text == "RESUME"


def test_finish_run_saves_content_and_clears_the_held_text(engine, session):
    run = create(session, add_job(engine), resume_text="RESUME")
    finish_run(session, run.id, content={"questions": [{"question": "Q", "why_asked": "w", "answer": "A"}],
                                         "gaps": [], "ask_them": []},
               resume_label="Other", resume_source="library_match", model="m", cost_usd=0.02)
    again = get_run(session, run.id)
    assert again.status == "ready" and again.content["questions"][0]["answer"] == "A"
    assert again.resume_label == "Other" and again.resume_source == "library_match"
    assert again.context_text is None and again.resume_text is None and again.error is None
    assert get_run(session, 9999) is None


def test_fail_run_records_the_error_and_clears_the_held_text(engine, session):
    run = create(session, add_job(engine), resume_text="RESUME")
    fail_run(session, run.id, "The AI is down.")
    again = get_run(session, run.id)
    assert again.status == "error" and again.error == "The AI is down." and again.resume_text is None


def test_list_runs_is_newest_first(engine, session):
    job = add_job(engine)
    a, b = done(session, job, 0), done(session, job, 5)
    assert [r.id for r in list_runs(session, job)] == [b.id, a.id]


def test_eleventh_run_prunes_the_oldest_for_that_job_only(engine, session):
    a, b = add_job(engine), add_job(engine, title="Other")
    first = done(session, a, 0)
    for n in range(1, KEEP_RUNS + 1):
        done(session, a, n)
    other = done(session, b, 0)
    runs = list_runs(session, a)
    assert len(runs) == KEEP_RUNS and first.id not in [r.id for r in runs]
    assert [r.id for r in list_runs(session, b)] == [other.id]


def test_paste_runs_have_no_job_and_only_the_newest_are_kept(engine, session):
    job = add_job(engine)
    kept = done(session, job, 0)
    first = done(session, None, 0)
    for n in range(1, KEEP_PASTE_RUNS + 1):
        done(session, None, n)
    assert get_run(session, first.id) is None
    assert get_run(session, kept.id) is not None  # a job's run is never pruned by paste runs


def test_a_run_generating_too_long_becomes_an_error(engine, session):
    run = create(session, add_job(engine))
    assert expire_if_stale(session, run, T0 + TIMEOUT - timedelta(seconds=1)).status == "generating"
    expired = expire_if_stale(session, run, T0 + TIMEOUT + timedelta(seconds=1))
    assert expired.status == "error" and "timed out" in expired.error


def test_expire_leaves_finished_runs_alone(engine, session):
    run = done(session, add_job(engine))
    assert expire_if_stale(session, run, T0 + timedelta(days=1)).status == "ready"


def test_the_held_cover_letter_is_cleared_when_a_run_finishes_or_fails(engine, session):
    job = add_job(engine)
    ok = create(session, job, cover_text="COVER", cover_label="letter.docx")
    assert get_run(session, ok.id).cover_text == "COVER"
    finish_run(session, ok.id, content=CONTENT, resume_label="Main", resume_source="default", model="m", cost_usd=0,
               cover_label="letter.docx")
    assert get_run(session, ok.id).cover_text is None and get_run(session, ok.id).cover_label == "letter.docx"
    bad = create(session, job, 1, cover_text="COVER")
    fail_run(session, bad.id, "boom")
    assert get_run(session, bad.id).cover_text is None
