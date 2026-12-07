import json

import pytest
from docx_fixtures import make_resume_docx
from fakes import FakeProvider, add_job, ready_profile
from fastapi.testclient import TestClient
from sqlmodel import Session

from jobmecloud.api.app import create_app
from jobmecloud.db.models import Job
from jobmecloud.llm.errors import ProviderAuthError
from jobmecloud.resumes.store import load_index

REPLY = json.dumps({
    "questions": [{"question": "Tell me about pipelines", "why_asked": "Core", "answer": "Built X"}],
    "gaps": [{"requirement": "Kafka", "what_is_missing": "none", "how_to_handle": "Say so"}],
    "ask_them": [{"question": "Team size?", "why": "Interest"}],
})


def make(data_dir, replies=None, raises=None):
    ready_profile(data_dir)
    provider = FakeProvider(replies=replies if replies is not None else [REPLY], raises=raises)
    app = create_app(data_dir, provider_builder=lambda c: provider)
    app.state.provider = provider
    return app


@pytest.fixture
def app(data_dir):
    with TestClient(make(data_dir)) as c:
        yield c.app


def start(app, **form):
    files = form.pop("files", None)
    return TestClient(app).post("/api/prep", data={k: str(v) for k, v in form.items()}, files=files)


def run(app, **form):
    """Queue a run and open it: in tests the worker finishes inside the request. A refused start is returned as is."""
    r = start(app, **form)
    if r.status_code not in (200, 202):
        return r
    return TestClient(app).get(f"/api/prep/{r.json()['id']}")


def put_folder_resume(app, job_id, name="resume.docx", data=None):
    folder = app.state.data_dir / "applications" / "2026-12-01_Acme_Eng"
    folder.mkdir(parents=True)
    (folder / name).write_bytes(data or make_resume_docx())
    with Session(app.state.engine) as s:
        job = s.get(Job, job_id)
        job.docs_folder = str(folder)
        s.add(job)
        s.commit()


def test_prep_for_a_job_uses_the_job_folder_resume_and_saves_a_run(app):
    job = add_job(app.state.engine)
    put_folder_resume(app, job)
    r = run(app, job_id=job)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["resume_source"] == "job_folder" and body["id"] and body["content"]["questions"][0]["answer"] == "Built X"
    assert "Jordan Example" in json.dumps(app.state.provider.calls[0]["messages"])
    assert body["status"] == "ready"
    listed = TestClient(app).get(f"/api/jobs/{job}/prep").json()
    assert [x["id"] for x in listed] == [body["id"]]
    assert "content" not in listed[0]
    opened = TestClient(app).get(f"/api/prep/{body['id']}").json()
    assert opened["content"]["gaps"][0]["requirement"] == "Kafka"


def test_prep_without_a_job_has_no_job_and_is_never_listed(app):
    job = add_job(app.state.engine)
    r = run(app, text="Recruiter says: Staff engineer, lots of Kafka")
    assert r.status_code == 200 and r.json()["job_id"] is None and r.json()["status"] == "ready"
    assert r.json()["resume_source"] == "default"
    assert "Kafka" in json.dumps(app.state.provider.calls[0]["messages"])
    assert TestClient(app).get(f"/api/jobs/{job}/prep").json() == []


def test_uploaded_resume_is_used_and_not_added_to_the_library(app):
    before = len(load_index(app.state.data_dir).resumes)
    r = run(app, text="notes about the role", files={"file": ("mine.txt", b"UPLOADED RESUME BODY", "text/plain")})
    assert r.status_code == 200 and r.json()["resume_source"] == "uploaded" and r.json()["resume_label"] == "mine.txt"
    assert "UPLOADED RESUME BODY" in json.dumps(app.state.provider.calls[0]["messages"])
    assert len(load_index(app.state.data_dir).resumes) == before


def test_no_resume_returns_409(data_dir):
    app = make(data_dir)
    for entry in load_index(data_dir).resumes:
        (data_dir / "profile" / "resumes" / entry.filename).unlink()
    with TestClient(app):
        r = run(app, text="some notes")
    assert r.status_code == 409 and r.json()["detail"] == "No resume found. Upload one to continue."


def test_empty_description_and_no_text_returns_400(app):
    job = add_job(app.state.engine, description=None)
    r = run(app, job_id=job)
    assert r.status_code == 400 and "no description or notes" in r.json()["detail"]
    assert app.state.provider.calls == []


def test_unreadable_upload_returns_400(app):
    r = run(app, text="notes", files={"file": ("old.doc", b"x", "application/msword")})
    assert r.status_code == 400 and ".docx" in r.json()["detail"]


def test_provider_error_leaves_a_failed_run_with_a_message_and_no_content(data_dir):
    app = make(data_dir, raises=ProviderAuthError("bad key"))
    with TestClient(app):
        job = add_job(app.state.engine)
        r = run(app, job_id=job)
        assert r.status_code == 200 and r.json()["status"] == "error" and r.json()["error"] and r.json()["content"] == {}
        listed = TestClient(app).get(f"/api/jobs/{job}/prep").json()
        assert [x["status"] for x in listed] == ["error"]


def test_resume_for_reports_found_and_not_found(app):
    job = add_job(app.state.engine)
    assert TestClient(app).get(f"/api/prep/resume-for/{job}").json()["source"] == "default"
    put_folder_resume(app, job)
    found = TestClient(app).get(f"/api/prep/resume-for/{job}").json()
    assert found["found"] is True and found["source"] == "job_folder" and "resume.docx" in found["label"]
    assert app.state.provider.calls == []


def test_unknown_job_and_run_return_404(app):
    c = TestClient(app)
    assert c.get("/api/prep/resume-for/999").status_code == 404
    assert c.get("/api/jobs/999/prep").status_code == 404
    assert c.get("/api/prep/999").status_code == 404
    assert run(app, job_id=999).status_code == 404


def test_start_returns_the_id_and_status_without_the_content(app):
    r = start(app, text="notes")
    assert r.status_code == 200 and set(r.json()) == {"id", "status"} and r.json()["status"] == "ready"


def test_a_real_queue_returns_202_and_the_run_waits_as_generating(app):
    class Queue:
        synchronous_docs = False
        started: list = []

        def start_prep(self, run_id):
            self.started.append(run_id)

    app.state.dispatcher = Queue()
    r = start(app, text="notes")
    assert r.status_code == 202 and r.json()["status"] == "generating" and Queue.started == [r.json()["id"]]
    assert app.state.provider.calls == []
    assert TestClient(app).get(f"/api/prep/{r.json()['id']}").json()["status"] == "generating"


def test_a_queue_that_cannot_start_fails_the_run_and_says_so(app):
    class Broken:
        synchronous_docs = False

        def start_prep(self, run_id):
            raise RuntimeError("no worker")

    app.state.dispatcher = Broken()
    job = add_job(app.state.engine)
    r = start(app, job_id=job)
    assert r.status_code == 502 and "could not be started" in r.json()["detail"]
    assert TestClient(app).get(f"/api/jobs/{job}/prep").json()[0]["status"] == "error"


def test_a_run_stuck_generating_is_reported_as_timed_out(app):
    from datetime import datetime, timedelta, timezone

    from jobmecloud.prep.store import create_run

    job = add_job(app.state.engine)
    with Session(app.state.engine) as s:
        old = create_run(s, job_id=job, resume_id=None, resume_label="Main", resume_source="default",
                         context_text="x", resume_text=None, now=datetime.now(timezone.utc) - timedelta(minutes=10)).id
    got = TestClient(app).get(f"/api/prep/{old}").json()
    assert got["status"] == "error" and "timed out" in got["error"]


def test_job_status_and_score_unchanged_after_prep(app):
    job = add_job(app.state.engine, match_score=80)
    run(app, job_id=job)
    with Session(app.state.engine) as s:
        j = s.get(Job, job)
        assert j.status == "New" and j.match_score == 80


def test_a_job_with_only_notes_is_prepared_from_the_notes(app):
    job = add_job(app.state.engine, description=None, notes="2026-12-01: POSTING TEXT: Own the Kafka platform.")
    r = run(app, job_id=job)
    assert r.status_code == 200 and r.json()["status"] == "ready"
    assert "Own the Kafka platform." in json.dumps(app.state.provider.calls[0]["messages"])


def test_an_uploaded_cover_letter_is_used_and_named(app):
    r = run(app, text="notes", files={"cover_file": ("letter.txt", b"MY COVER LETTER BODY", "text/plain")})
    assert r.status_code == 200 and r.json()["cover_label"] == "letter.txt"
    assert "MY COVER LETTER BODY" in json.dumps(app.state.provider.calls[0]["messages"])


def test_the_job_folder_cover_letter_is_found_automatically(app):
    job = add_job(app.state.engine)
    put_folder_resume(app, job)
    (app.state.data_dir / "applications" / "2026-12-01_Acme_Eng" / "cover-letter.md").write_bytes(b"FOLDER LETTER")
    found = TestClient(app).get(f"/api/prep/resume-for/{job}").json()
    assert "cover-letter.md" in found["cover_label"]
    got = run(app, job_id=job)
    assert "FOLDER LETTER" in json.dumps(app.state.provider.calls[0]["messages"])
    assert "cover-letter.md" in got.json()["cover_label"]


def test_an_unreadable_cover_letter_returns_400(app):
    r = run(app, text="notes", files={"cover_file": ("old.doc", b"x", "application/msword")})
    assert r.status_code == 400 and ".docx" in r.json()["detail"]


def test_no_cover_letter_gives_an_empty_label(app):
    job = add_job(app.state.engine)
    assert TestClient(app).get(f"/api/prep/resume-for/{job}").json()["cover_label"] is None
    assert run(app, job_id=job).json()["cover_label"] == ""
