from datetime import datetime, timezone

from docx_fixtures import make_resume_docx

from jobmecloud.config.profile import MasterResume
from jobmecloud.db.models import Job
from jobmecloud.prep.resume_source import find_cover_letter, find_resume
from jobmecloud.resumes.store import add_resume

NOW = datetime(2026, 11, 12, tzinfo=timezone.utc)


def library(data_dir, name, text, default=False):
    return add_resume(data_dir, name=name, filename=f"{name}.txt", data=text.encode(), reading=MasterResume(),
                      mapping=None, make_default=default, now=NOW)


def job_in(data_dir, folder_name="2026-12-01_Acme_Eng", files=None, outside=False):
    base = data_dir / ("elsewhere" if outside else "applications")
    folder = base / folder_name
    folder.mkdir(parents=True)
    for name, data in (files or {}).items():
        (folder / name).write_bytes(data)
    return Job(id=1, employer="Acme", title="Eng", origin="manual", first_seen_at=NOW, status="New",
               description="d", docs_folder=str(folder))


def test_job_folder_resume_wins_over_library(data_dir):
    library(data_dir, "Main", "LIBRARY TEXT", default=True)
    job = job_in(data_dir, files={"resume.docx": make_resume_docx()})
    found = find_resume(data_dir, job, resume_id=None)
    assert found.source == "job_folder" and "Jordan Example" in found.text and "resume.docx" in found.label


def test_folder_with_only_a_cover_letter_falls_through_to_default(data_dir):
    library(data_dir, "Main", "LIBRARY TEXT", default=True)
    job = job_in(data_dir, files={"cover_letter.docx": make_resume_docx()})
    found = find_resume(data_dir, job, resume_id=None)
    assert found.source == "default" and found.text == "LIBRARY TEXT" and found.label == "Main"


def test_folder_outside_applications_dir_is_ignored(data_dir):
    library(data_dir, "Main", "LIBRARY TEXT", default=True)
    job = job_in(data_dir, files={"resume.txt": b"SECRET"}, outside=True)
    assert find_resume(data_dir, job, resume_id=None).source == "default"


def test_missing_folder_falls_through(data_dir):
    library(data_dir, "Main", "LIBRARY TEXT", default=True)
    job = job_in(data_dir)
    job.docs_folder = str(data_dir / "applications" / "gone")
    assert find_resume(data_dir, job, resume_id=None).source == "default"


def test_explicit_resume_id_wins_over_folder(data_dir):
    library(data_dir, "Main", "LIBRARY TEXT", default=True)
    other = library(data_dir, "Other", "OTHER TEXT")
    job = job_in(data_dir, files={"resume.txt": b"FOLDER"})
    found = find_resume(data_dir, job, resume_id=other.id)
    assert found.source == "library_match" and found.text == "OTHER TEXT" and found.label == "Other"


def test_nothing_anywhere_returns_none(data_dir):
    assert find_resume(data_dir, None, resume_id=None) is None
    assert find_resume(data_dir, job_in(data_dir), resume_id=None) is None


def test_pick_result_used_when_no_folder_resume(data_dir):
    library(data_dir, "Main", "LIBRARY TEXT", default=True)
    other = library(data_dir, "Other", "OTHER TEXT")
    found = find_resume(data_dir, job_in(data_dir), resume_id=None, pick=lambda: other.id)
    assert found.source == "library_match" and found.text == "OTHER TEXT"


def test_no_job_uses_the_default(data_dir):
    library(data_dir, "Main", "LIBRARY TEXT", default=True)
    assert find_resume(data_dir, None, resume_id=None).source == "default"


def test_cover_letter_is_read_from_the_job_folder(data_dir):
    job = job_in(data_dir, files={"cover-letter.docx": make_resume_docx()})
    found = find_cover_letter(data_dir, job)
    assert found.source == "job_folder" and "cover-letter.docx" in found.label and "Jordan Example" in found.text


def test_no_cover_letter_in_the_folder_or_no_folder_is_none(data_dir):
    assert find_cover_letter(data_dir, job_in(data_dir, files={"resume.txt": b"R"})) is None
    assert find_cover_letter(data_dir, None) is None


def test_cover_letter_outside_the_applications_dir_is_ignored(data_dir):
    assert find_cover_letter(data_dir, job_in(data_dir, files={"cover-letter.md": b"SECRET"}, outside=True)) is None
