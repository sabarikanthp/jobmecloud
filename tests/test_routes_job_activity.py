from datetime import date, datetime, timedelta, timezone

from sqlmodel import Session

from jobmecloud.db.models import Job


def _day(d: int) -> datetime:
    return datetime(2026, 11, d, tzinfo=timezone.utc)


def _job(client, status="Applied", applied=None, outcome=None):
    with Session(client.app.state.engine) as s:
        s.add(Job(employer="Northwind Labs", title="Data Engineer", origin="scout", status=status,
                  first_seen_at=_day(1), applied_at=applied, outcome_at=outcome))
        s.commit()


def test_counts_applied_and_rejected_per_day(client):
    client.app.state.today = lambda: date(2026, 11, 20)
    _job(client, applied=_day(20))
    _job(client, applied=_day(14))
    _job(client, applied=datetime(2026, 9, 21, tzinfo=timezone.utc))  # one day before the range
    _job(client, status="Rejected", applied=_day(14), outcome=_day(19))  # counts on both days
    _job(client, status="Withdrawn", outcome=_day(19))  # not a rejection
    _job(client, status="Rejected")  # no rejection date

    body = client.get("/api/jobs/activity").json()

    assert [d["date"] for d in body["days"]] == [(date(2026, 9, 22) + timedelta(days=n)).isoformat() for n in range(60)]
    by_day = {d["date"]: (d["applied"], d["rejected"]) for d in body["days"]}
    assert by_day["2026-11-14"] == (2, 0)
    assert by_day["2026-11-19"] == (0, 1)
    assert by_day["2026-11-20"] == (1, 0)
    assert by_day["2026-11-15"] == (0, 0)
    assert body["undated_rejections"] == 1
