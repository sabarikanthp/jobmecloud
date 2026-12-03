"""The content of a tailored resume and cover letter, and the schema the AI fills in."""

from pydantic import BaseModel

from jobmecloud.config.profile import MasterResume


class TailoredBullet(BaseModel):
    source: int  # index into the original role's bullets
    text: str


class TailoredRole(BaseModel):
    role: int  # index into MasterResume.roles
    bullets: list[TailoredBullet]  # in display order; leaving one out drops it


class TailoredLine(BaseModel):
    source: int  # index into the resume's highlight or competency lines
    text: str


class TailoredContent(BaseModel):
    headline: str  # "" when the resume has no headline
    summary: str
    roles: list[TailoredRole]
    skills: list[str]
    highlights: list[TailoredLine] = []  # "Selected Impact" lines, in display order
    competencies: list[TailoredLine] = []  # "Category: item; item" lines, in display order


class CoverLetter(BaseModel):
    greeting: str  # "Dear Hiring Manager,"
    paragraphs: list[str]
    sign_off: str  # "Sincerely,"


class Draft(BaseModel):
    content: TailoredContent
    letter: CoverLetter
    changes: list[str]  # what changed and why, one line each
    not_applied: list[str] = []  # things the user asked for that could not be done, one line each
    impact: str = ""  # two or three sentences: what changed and how that strengthens the resume for this job
    gaps: list[str] = []  # what the posting asks for that the documents do not show


def _str() -> dict:
    return {"type": "string"}


def _int() -> dict:
    return {"type": "integer"}


def _list(items: dict) -> dict:
    return {"type": "array", "items": items}


def _obj(properties: dict) -> dict:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


DRAFT_SCHEMA = _obj({
    "content": _obj({
        "headline": _str(),
        "summary": _str(),
        "roles": _list(_obj({
            "role": _int(),
            "bullets": _list(_obj({"source": _int(), "text": _str()})),
        })),
        "skills": _list(_str()),
        "highlights": _list(_obj({"source": _int(), "text": _str()})),
        "competencies": _list(_obj({"source": _int(), "text": _str()})),
    }),
    "letter": _obj({
        "greeting": _str(),
        "paragraphs": _list(_str()),
        "sign_off": _str(),
    }),
    "changes": _list(_str()),
    "not_applied": _list(_str()),
    "impact": _str(),
    "gaps": _list(_str()),
})


def original_content(resume: MasterResume, headline: str = "", highlights: list[str] | None = None,
                     competencies: list[str] | None = None) -> TailoredContent:
    """Every bullet, in order, in the original wording."""
    return TailoredContent(
        headline=headline,
        summary=resume.summary,
        roles=[
            TailoredRole(
                role=i,
                bullets=[TailoredBullet(source=j, text=b) for j, b in enumerate(r.bullets)],
            )
            for i, r in enumerate(resume.roles)
        ],
        skills=list(resume.skills),
        highlights=[TailoredLine(source=i, text=t) for i, t in enumerate(highlights or [])],
        competencies=[TailoredLine(source=i, text=t) for i, t in enumerate(competencies or [])],
    )
