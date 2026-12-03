"""The parts of a resume file that the reading does not hold, and the person's confirmed facts.

A reading keeps the summary, roles, bullets and skills. Many resumes also have a "Selected Impact"
list and categorised "Core Competencies" lines, plus lines such as a title progression under a role.
They are found here from the mapped file, so no stored data has to change.
"""

import re
from dataclasses import dataclass, field

from jobmecloud.resumes.mapping import ResumeMapping

HIGHLIGHT_HEADINGS = {"selected impact", "key achievements", "selected achievements", "career highlights",
                      "highlights"}
COMPETENCY_HEADINGS = {"core competencies", "areas of expertise", "core skills", "key skills", "technical skills",
                       "skills"}
LABELLED_RE = re.compile(r"^[^:\t]{2,60}:\s+\S")
FACTS_HEADING_RE = re.compile(r"^.*confirmed (?:additional )?(?:experience|facts).*$", re.IGNORECASE | re.MULTILINE)


@dataclass
class Sections:
    highlights: list[str] = field(default_factory=list)  # "Label: result" lines, in file order
    competencies: list[str] = field(default_factory=list)  # "Category: item; item" lines, in file order
    other_text: str = ""  # lines the app never rewrites, which may still hold facts
    highlight_at: list[int] = field(default_factory=list)  # paragraph index of each highlight
    competency_at: list[int] = field(default_factory=list)


def _heading(text: str) -> str:
    return " ".join(text.split()).rstrip(":").casefold()


def read_sections(mapping: ResumeMapping) -> Sections:
    found = Sections()
    target: tuple[list[str], list[int]] | None = None
    other: list[str] = []
    for p in mapping.paragraphs:
        text = p.text.strip()
        if not text:
            continue
        name = _heading(text)
        if name in HIGHLIGHT_HEADINGS:
            target = (found.highlights, found.highlight_at)
        elif name in COMPETENCY_HEADINGS:
            target = (found.competencies, found.competency_at)
        elif target is not None and p.label in ("keep", "skills") and LABELLED_RE.match(text):
            target[0].append(text)
            target[1].append(p.index)
            continue
        else:
            target = None
        if p.label in ("keep", "title"):
            other.append(text)
    found.other_text = "\n".join(other)
    return found


def confirmed_facts(positioning: str) -> str:
    """The part of "Your strengths" that states experience: from a "confirmed experience" heading when
    there is one, so preferences written above it never reach a document; otherwise all of it."""
    text = positioning.strip()
    heading = FACTS_HEADING_RE.search(text)
    return text[heading.start():].strip() if heading else text
