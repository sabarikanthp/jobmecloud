"""Judge a posting's fit without adding it to JobMe."""

from fakes import add_job, extract_json, score_json
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from jobmecloud.db.models import ActivityLog, ApiKey, Job
from mcp_helpers import call_tool, make_key, ok
from test_check_job import LINK, POSTING_TEXT, make


def client(data_dir, **kw):
    return TestClient(make(data_dir, replies=[extract_json(), score_json(82)], **kw))


def jobs(c):
    with Session(c.app.state.engine) as s:
        return len(s.exec(select(Job)).all()), len(s.exec(select(ActivityLog)).all())


def test_a_pasted_posting_is_judged_and_nothing_is_saved(data_dir):
    c = client(data_dir)
    r = c.post("/api/jobs/preview-fit", json={"input": POSTING_TEXT})
    assert r.status_code == 200
    d = r.json()
    assert d["saved"] is False and d["posting_open"] is True
    assert d["fit"]["score"] == 82 and d["fit"]["reasons"] == "Fits" and "gaps" in d["fit"] and d["fit"]["model"]
    assert d["posting"]["employer"] == "Northwind Labs" and d["posting"]["title"] == "Senior Data Engineer"
    assert jobs(c) == (0, 0)


def test_a_link_is_fetched_and_judged_without_saving(data_dir):
    c = client(data_dir)
    r = c.post("/api/jobs/preview-fit", json={"input": LINK})
    assert r.status_code == 200 and r.json()["fit"]["score"] == 82
    assert c.app.state.fetched == [LINK] and jobs(c) == (0, 0)


def test_a_posting_already_in_jobme_is_not_touched(data_dir):
    c = client(data_dir)
    jid = add_job(c.app.state.engine, match_score=40)
    c.post("/api/jobs/preview-fit", json={"input": POSTING_TEXT})
    with Session(c.app.state.engine) as s:
        assert s.get(Job, jid).match_score == 40


def test_too_short_empty_and_unknown_model_are_refused(data_dir):
    c = client(data_dir)
    assert c.post("/api/jobs/preview-fit", json={"input": "short"}).status_code == 422
    assert c.post("/api/jobs/preview-fit", json={"input": ""}).status_code == 400
    assert c.post("/api/jobs/preview-fit", json={"input": POSTING_TEXT, "model": "nope"}).status_code == 400


def test_preview_fit_tool_returns_the_fit_counts_toward_the_limit_and_saves_nothing(data_dir):
    with client(data_dir) as c:
        k = make_key(c, "readwrite")
        out = ok(call_tool(c, k, "preview_fit", input=POSTING_TEXT))
        assert out["fit"]["score"] == 82 and out["saved"] is False
        assert jobs(c) == (0, 0)
        with Session(c.app.state.engine) as s:
            assert s.exec(select(ApiKey)).first().ai_count == 1
