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


def run(app, **form):
    files = form.pop("files", None)
    return TestClient(app).post("/api/prep", data={k: str(v) for k, v in form.items()}, files=files)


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
    listed = TestClient(app).get(f"/api/jobs/{job}/prep").json()
    assert [x["id"] for x in listed] == [body["id"]]
    assert "content" not in listed[0]
    opened = TestClient(app).get(f"/api/prep/{body['id']}").json()
    assert opened["content"]["gaps"][0]["requirement"] == "Kafka"


def test_prep_without_a_job_is_not_saved(app):
    r = run(app, text="Recruiter says: Staff engineer, lots of Kafka")
    assert r.status_code == 200 and r.json()["id"] is None and r.json()["resume_source"] == "default"
    assert "Kafka" in json.dumps(app.state.provider.calls[0]["messages"])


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
    assert r.status_code == 400 and "job description" in r.json()["detail"]
    assert app.state.provider.calls == []


def test_unreadable_upload_returns_400(app):
    r = run(app, text="notes", files={"file": ("old.doc", b"x", "application/msword")})
    assert r.status_code == 400 and ".docx" in r.json()["detail"]


def test_provider_error_returns_502_and_saves_nothing(data_dir):
    app = make(data_dir, raises=ProviderAuthError("bad key"))
    with TestClient(app):
        job = add_job(app.state.engine)
        r = run(app, job_id=job)
        assert r.status_code == 502
        assert TestClient(app).get(f"/api/jobs/{job}/prep").json() == []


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


def test_job_status_and_score_unchanged_after_prep(app):
    job = add_job(app.state.engine, match_score=80)
    run(app, job_id=job)
    with Session(app.state.engine) as s:
        j = s.get(Job, job)
        assert j.status == "New" and j.match_score == 80
