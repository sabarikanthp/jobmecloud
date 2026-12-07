from datetime import datetime, timedelta, timezone

from fakes import add_job
from sqlalchemy import inspect

from jobmecloud.prep.store import KEEP_RUNS, get_run, list_runs, save_run

T0 = datetime(2026, 12, 1, tzinfo=timezone.utc)
CONTENT = {"questions": [], "gaps": [], "ask_them": []}


def save(session, job_id, n, content=None):
    return save_run(session, job_id=job_id, resume_label="Main", resume_source="default",
                    content=content or CONTENT, model="m", cost_usd=0.01, now=T0 + timedelta(minutes=n))


def test_migrate_creates_the_prep_table(engine):
    assert "interviewprep" in inspect(engine).get_table_names()


def test_save_run_round_trips_content(engine, session):
    job = add_job(engine)
    run = save(session, job, 0, {"questions": [{"question": "Q", "why_asked": "w", "answer": "A"}], "gaps": [], "ask_them": []})
    again = get_run(session, run.id)
    assert again.content["questions"][0]["answer"] == "A" and again.resume_label == "Main"
    assert get_run(session, 9999) is None


def test_list_runs_is_newest_first(engine, session):
    job = add_job(engine)
    a, b = save(session, job, 0), save(session, job, 5)
    assert [r.id for r in list_runs(session, job)] == [b.id, a.id]


def test_eleventh_run_prunes_the_oldest_for_that_job_only(engine, session):
    a, b = add_job(engine), add_job(engine, title="Other")
    first = save(session, a, 0)
    for n in range(1, KEEP_RUNS + 1):
        save(session, a, n)
    other = save(session, b, 0)
    runs = list_runs(session, a)
    assert len(runs) == KEEP_RUNS and first.id not in [r.id for r in runs]
    assert [r.id for r in list_runs(session, b)] == [other.id]
