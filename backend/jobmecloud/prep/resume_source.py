"""Which resume Interview Prep reads: the one in the job's folder, else the closest in the library, else the default."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from jobmecloud.config.settings import load_settings
from jobmecloud.applydocs.output import COVER_NAMES
from jobmecloud.db.models import Job
from jobmecloud.importers.text import ImportFileError, extract_text
from jobmecloud.resumes.store import default_entry, file_path, get_entry

FOLDER_NAMES = ("resume.docx", "resume.pdf", "resume.txt", "resume.md")


@dataclass
class FoundResume:
    text: str
    label: str
    source: str  # job_folder / library_match / default / uploaded


def _library(data_dir: Path, resume_id: str, source: str) -> FoundResume | None:
    try:
        entry = get_entry(data_dir, resume_id)
        text = extract_text(entry.filename, file_path(data_dir, entry).read_bytes())
    except (KeyError, OSError, ImportFileError):
        return None
    return FoundResume(text, entry.name, source) if text.strip() else None


def _from_folder(data_dir: Path, job: Job | None, names: tuple[str, ...], what: str) -> FoundResume | None:
    """A document the app wrote into the job's own folder (only a folder inside the applications folder)."""
    if job is None or not job.docs_folder:
        return None
    apps = load_settings(data_dir).applications_path(data_dir).resolve()
    folder = Path(job.docs_folder).resolve()
    if not folder.is_dir() or not folder.is_relative_to(apps):
        return None
    for name in names:
        path = folder / name
        if path.is_file():
            try:
                text = extract_text(name, path.read_bytes())
            except (OSError, ImportFileError):
                continue
            if text.strip():
                return FoundResume(text, f"This job's {what} ({name})", "job_folder")
    return None


def find_cover_letter(data_dir: Path, job: Job | None) -> FoundResume | None:
    """The cover letter in the job's folder, if one was written. There is no library of cover letters."""
    return _from_folder(data_dir, job, COVER_NAMES, "cover letter")


def find_resume(data_dir: Path, job: Job | None, *, resume_id: str | None,
                pick: Callable[[], str | None] | None = None) -> FoundResume | None:
    """An explicit choice wins; then the job's own folder; then the closest library resume; then the default."""
    if resume_id:
        found = _library(data_dir, resume_id, "library_match")
        if found:
            return found
    found = _from_folder(data_dir, job, FOLDER_NAMES, "resume")
    if found:
        return found
    picked = pick() if pick else None
    if picked:
        found = _library(data_dir, picked, "library_match")
        if found:
            return found
    entry = default_entry(data_dir)
    return _library(data_dir, entry.id, "default") if entry else None
