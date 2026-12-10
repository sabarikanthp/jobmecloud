from datetime import datetime, timezone

from sqlmodel import Session, select

from jobmecloud.db.models import ActivityLog, Contact, FollowUp, Interview, Job

NOW = datetime(2026, 11, 12, 15, tzinfo=timezone.utc)


def _job(client, **kw) -> int:
    with Session(client.app.state.engine) as s:
        j = Job(employer="Northwind Labs", title="Data Engineer", origin="scout", status="Applied",
                first_seen_at=NOW, **kw)
        s.add(j)
        s.commit()
        return j.id


def test_delete_job_removes_it_and_its_rows_but_keeps_contacts(client):
    jid = _job(client)
    repost = _job(client, repost_of_id=jid)
    client.post("/api/contacts", json={"name": "Jordan Example", "job_id": jid})
    client.post(f"/api/jobs/{jid}/interviews", json={"stage": "Phone"})
    with Session(client.app.state.engine) as s:
        s.add(FollowUp(job_id=jid, type="check_in", due_date=NOW.date(), status="Open", created_at=NOW))
        s.commit()

    assert client.delete(f"/api/jobs/{jid}").status_code == 204

    assert client.get(f"/api/jobs/{jid}").status_code == 404
    with Session(client.app.state.engine) as s:
        assert s.exec(select(Interview).where(Interview.job_id == jid)).all() == []
        assert s.exec(select(FollowUp).where(FollowUp.job_id == jid)).all() == []
        assert s.exec(select(ActivityLog).where(ActivityLog.job_id == jid)).all() == []
        assert [c.job_id for c in s.exec(select(Contact))] == [None]
        assert s.get(Job, repost).repost_of_id is None


def test_delete_missing_job_is_404(client):
    r = client.delete("/api/jobs/999")
    assert (r.status_code, r.json()["detail"]) == (404, "No job with that id")
