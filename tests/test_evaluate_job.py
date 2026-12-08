"""Find a job's posting by itself and judge its fit: saved text, the job's link, links in the notes, the notes."""

from fakes import add_job, extract_json, score_json
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from jobmecloud.db.models import ApiKey, Job
from jobmecloud.llm.search import FetchResult
from mcp_helpers import call_tool, make_key, ok
from test_check_job import PAGE, make

GOOD = "https://jobs.northwind.example/roles/1001"
BAD = "https://old.northwind.example/gone"
PROSE = "Senior Data Engineer at Northwind Labs. You will build data pipelines and own delivery. " * 4


def fetcher(good=()):
    return lambda url: FetchResult(url, 200, PAGE) if url in good else FetchResult(url, 404, "")


def evaluate(c, jid):
    return c.post(f"/api/jobs/{jid}/evaluate", json={})


def stored(c, jid):
    with Session(c.app.state.engine) as s:
        return s.get(Job, jid)


def client(data_dir, good=(), replies=None):
    app = make(data_dir, replies=replies or [extract_json(), score_json(82)], fetch=fetcher(good))
    return TestClient(app)


def test_the_jobs_own_link_is_read_then_the_fit_is_scored(data_dir):
    c = client(data_dir, good=[GOOD])
    jid = add_job(c.app.state.engine, description=None, apply_url=GOOD)
    r = evaluate(c, jid)
    assert r.status_code == 200 and r.json()["read_from"] == "the job's link"
    assert r.json()["fit"]["score"] == 82 and stored(c, jid).match_score == 82 and stored(c, jid).description


def test_a_dead_link_falls_back_to_a_link_in_the_notes(data_dir):
    c = client(data_dir, good=[GOOD])
    jid = add_job(c.app.state.engine, description=None, apply_url=BAD, notes=f"Found it here: {GOOD}.")
    r = evaluate(c, jid)
    assert r.status_code == 200 and r.json()["read_from"] == "a link in the notes"
    assert c.app.state.fetched == [BAD, GOOD]


def test_notes_holding_the_posting_text_are_used_when_no_link_works(data_dir):
    c = client(data_dir)
    jid = add_job(c.app.state.engine, description=None, apply_url=BAD, notes=PROSE)
    r = evaluate(c, jid)
    assert r.status_code == 200 and r.json()["read_from"] == "the job's notes"
    assert stored(c, jid).description.startswith("Senior Data Engineer") and stored(c, jid).match_score == 82


def test_nothing_to_read_says_what_was_tried_and_changes_nothing(data_dir):
    c = client(data_dir)
    jid = add_job(c.app.state.engine, description=None, apply_url=BAD, notes="call recruiter")
    r = evaluate(c, jid)
    assert r.status_code == 422 and BAD in r.json()["detail"] and "notes" in r.json()["detail"]
    assert stored(c, jid).match_score is None and stored(c, jid).description is None


def test_a_description_already_saved_is_judged_without_fetching(data_dir):
    c = client(data_dir, replies=[score_json(70)])
    jid = add_job(c.app.state.engine, description=PROSE, apply_url=GOOD)
    r = evaluate(c, jid)
    assert r.status_code == 200 and r.json()["read_from"] == "the description already saved"
    assert c.app.state.fetched == []


def test_add_and_evaluate_job_adds_the_job_and_scores_it(data_dir):
    with client(data_dir, good=[GOOD]) as c:
        k = make_key(c, "readwrite")
        out = ok(call_tool(c, k, "add_and_evaluate_job", employer="Northwind Labs", title="Data Lead", apply_url=GOOD))
        assert out["fit"]["score"] == 82 and out["read_from"] == "the job's link"
        with Session(c.app.state.engine) as s:
            assert s.get(Job, out["job"]["id"]).match_score == 82
            assert s.exec(select(ApiKey)).first().ai_count == 1


def test_add_and_evaluate_job_keeps_the_job_when_nothing_can_be_read(data_dir):
    with client(data_dir) as c:
        k = make_key(c, "readwrite")
        out = ok(call_tool(c, k, "add_and_evaluate_job", employer="Northwind Labs", title="Data Lead", apply_url=BAD))
        assert out["fit"] is None and "Tried" in out["fit_error"]
        with Session(c.app.state.engine) as s:
            assert s.get(Job, out["job"]["id"]) is not None


def test_evaluate_job_tool_scores_an_existing_job(data_dir):
    with client(data_dir, good=[GOOD]) as c:
        k = make_key(c, "readwrite")
        jid = add_job(c.app.state.engine, description=None, apply_url=GOOD)
        assert ok(call_tool(c, k, "evaluate_job", job=jid))["fit"]["score"] == 82
