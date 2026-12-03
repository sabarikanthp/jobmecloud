"""The code check: plain code that keeps a tailored resume and cover letter truthful.

It enforces numbers (which include years), skills and "Do not claim" terms in the
rewritten text. Named employers and certifications inside prose are left to the
AI self-check; employers, titles, dates and degrees sit in paragraphs that
ApplyDocs never rewrites.
"""

import re

from jobmecloud.applydocs.content import (
    CoverLetter,
    Draft,
    TailoredBullet,
    TailoredContent,
    TailoredLine,
    TailoredRole,
)
from jobmecloud.applydocs.sections import Sections, confirmed_facts
from jobmecloud.applydocs.tailor import EAGER_PHRASES, GAP_PHRASES
from jobmecloud.config.profile import MasterResume, SearchProfile

NUMBER_RE = re.compile(r"\d[\d,.]*%?")
DEFAULT_GREETING = "Dear Hiring Manager,"
DEFAULT_SIGN_OFF = "Sincerely,"
LETTER_LINE_CHARS = 120
HEADLINE_CHARS = 200
HEADLINE_SPLIT_RE = re.compile(r"[|·•–—;,/]|\s-\s")
HEADLINE_SEGMENT_RE = re.compile(r"\s*[|·•]\s*")  # the separate parts of a headline
UNSUPPORTED = "it used wording that isn't in your resume"
PHRASE_STRIP = '.,:;!?"\'()[]'
# A headline phrase with one of these is a title, so it must appear as written somewhere.
TITLE_WORDS = {"architect", "chief", "cio", "cto", "director", "founder", "head", "lead", "manager", "officer",
               "president", "principal", "senior", "staff", "vice", "vp"}
JOINING_WORDS = {"&", "and", "of", "for", "the", "in", "to"}


def numbers_in(text: str) -> set[str]:
    return {m.rstrip(".,") for m in NUMBER_RE.findall(text)}


def _banned_term(text: str, terms: list[str]) -> str | None:
    for term in terms:
        if re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", text, re.IGNORECASE):
            return term
    return None


def _resume_numbers(resume: MasterResume) -> set[str]:
    parts = [resume.summary]
    for role in resume.roles:
        parts += [*role.bullets, role.start, role.end]
    for edu in resume.education:
        parts += [edu.degree, edu.field, edu.year]
    for cert in resume.certifications:
        parts += [cert.name, cert.issuer, cert.year]
    return numbers_in(" ".join(parts))


def _problem(text: str, allowed: set[str], terms: list[str]) -> str | None:
    """Why this text can't be kept, or None if it is fine."""
    if numbers_in(text) - allowed:
        return "it added a number"
    term = _banned_term(text, terms)
    return f"it mentioned {term}" if term else None


def _check_bullets(
    role: TailoredRole, resume: MasterResume, terms: list[str], notes: list[str]
) -> TailoredRole:
    title = resume.roles[role.role].title
    originals = resume.roles[role.role].bullets
    kept: list[TailoredBullet] = []
    used: set[int] = set()
    for b in role.bullets:
        if not 0 <= b.source < len(originals):
            notes.append(f"Removed a bullet that wasn't in your resume ({title}).")
            continue
        if b.source in used:
            continue  # the same bullet twice: keep the first
        used.add(b.source)
        original = originals[b.source]
        reason = _problem(b.text, numbers_in(original), terms)
        if reason:
            notes.append(f"Kept your original wording for a {title} bullet: {reason}.")
            b = TailoredBullet(source=b.source, text=original)
        kept.append(b)
    return TailoredRole(role=role.role, bullets=kept)


def _check_roles(
    roles: list[TailoredRole], resume: MasterResume, terms: list[str], notes: list[str]
) -> list[TailoredRole]:
    checked: list[TailoredRole] = []
    seen: set[int] = set()
    for role in roles:
        if not 0 <= role.role < len(resume.roles) or role.role in seen:
            continue
        seen.add(role.role)
        checked.append(_check_bullets(role, resume, terms, notes))
    for i, original in enumerate(resume.roles):
        if i not in seen:
            bullets = [TailoredBullet(source=j, text=t) for j, t in enumerate(original.bullets)]
            checked.append(TailoredRole(role=i, bullets=bullets))
    return checked


def _check_summary(
    summary: str, resume: MasterResume, allowed: set[str], terms: list[str], notes: list[str]
) -> str:
    reason = _problem(summary, allowed, terms)
    if not reason:
        return summary
    notes.append(f"Kept your original summary: {reason}.")
    return resume.summary


def _norm(text: str) -> str:
    """Casefolded, with every kind of space (non-breaking too) turned into one plain space."""
    return " ".join(text.casefold().split())


def _has_phrase(phrase: str, text: str) -> bool:
    return re.search(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", text) is not None


def _vocabulary(resume: MasterResume) -> list[str]:
    parts = [*resume.skills]
    for role in resume.roles:
        parts += [role.title, role.employer]
    for edu in resume.education:
        parts += [edu.school, edu.degree, edu.field]
    for cert in resume.certifications:
        parts.append(cert.name)
    return [_norm(p) for p in parts if p.strip()]


def _prose(resume: MasterResume) -> list[str]:
    parts = [resume.summary, *(b for role in resume.roles for b in role.bullets)]
    return [_norm(p) for p in parts if p.strip()]


def _headline_phrases(text: str) -> list[str]:
    phrases = (p.strip(PHRASE_STRIP + " ") for p in HEADLINE_SPLIT_RE.split(_norm(text)))
    return [p for p in phrases if p]


def _words(text: str) -> list[str]:
    return [w for w in (w.strip(PHRASE_STRIP) for w in _norm(text).split()) if w and w not in JOINING_WORDS]


def _phrase_allowed(phrase: str, original: str, vocabulary: list[str], prose: list[str]) -> bool:
    if _has_phrase(phrase, original) or any(_has_phrase(phrase, v) for v in vocabulary):
        return True
    words = _words(phrase)
    if len(phrase.split()) < 2:
        return False
    if any(_has_phrase(phrase, p) for p in prose):
        return True
    # A discipline ("enterprise architecture") may be named when every word of it is in the sources.
    # Titles may not be assembled this way.
    if TITLE_WORDS & set(words):
        return False
    return len(words) >= 2 and all(any(_has_phrase(w, p) for p in [original, *vocabulary, *prose]) for w in words)


def _headline_problem(text: str, original: str, resume: MasterResume, terms: list[str],
                      extra: str = "") -> str | None:
    if len(text) > HEADLINE_CHARS:
        return "it was too long"
    if numbers_in(text) - (_resume_numbers(resume) | numbers_in(original) | numbers_in(extra)):
        return "it added a number"
    term = _banned_term(text, terms)
    if term:
        return f"it mentioned {term}"
    vocabulary, source = _vocabulary(resume), _norm(original)
    prose = _prose(resume) + [_norm(line) for line in extra.splitlines() if line.strip()]
    if not all(_phrase_allowed(p, source, vocabulary, prose) for p in _headline_phrases(text)):
        return UNSUPPORTED
    return None


def _bad_segments(headline: str, original: str, resume: MasterResume, terms: list[str],
                  extra: str) -> list[tuple[str, str]]:
    """Each part of the headline that cannot be used, with why."""
    return [(part, reason) for part in HEADLINE_SEGMENT_RE.split(headline) if part
            and (reason := _headline_problem(part, original, resume, terms, extra))]


def _check_headline(headline: str, original: str, resume: MasterResume, terms: list[str],
                    notes: list[str], extra: str = "") -> str:
    """The drafted headline. Unsupported parts are left out when the first part, which names the role's
    discipline, and at least one other survive; otherwise the original headline stays."""
    if not original.strip():
        return ""
    headline = headline.strip()
    if not headline:
        return original
    reason = _headline_problem(headline, original, resume, terms, extra)
    if not reason:
        return headline
    parts = [p for p in HEADLINE_SEGMENT_RE.split(headline) if p]
    bad = _bad_segments(headline, original, resume, terms, extra)
    dropped = {part for part, _ in bad}
    kept = [p for p in parts if p not in dropped]
    if bad and len(kept) >= 2 and parts[0] not in dropped:
        trimmed = " | ".join(kept)
        if not _headline_problem(trimmed, original, resume, terms, extra):
            named = "; ".join(f'"{part}" ({why})' for part, why in bad)
            notes.append(f"Left out of your headline: {named}.")
            return trimmed
    if bad and reason == UNSUPPORTED:
        reason += " (" + ", ".join(f'"{part}"' for part, _ in bad) + ")"
    notes.append(f"Kept your original headline: {reason}.")
    return original


def _extra_sources(profile: SearchProfile, sections: Sections) -> str:
    """The sources beyond the reading: unrewritten resume lines and the confirmed facts."""
    return "\n".join([sections.other_text, confirmed_facts(profile.positioning), *sections.highlights,
                      *sections.competencies])


def headline_problems(draft: Draft, resume: MasterResume, profile: SearchProfile, original: str,
                      sections: Sections | None = None) -> list[str]:
    """What the code check would refuse in the headline, worded so the writer can fix it first."""
    headline = draft.content.headline.strip()
    if not original.strip() or not headline:
        return []
    extra = _extra_sources(profile, sections or Sections())
    terms = profile.do_not_claim
    reason = _headline_problem(headline, original, resume, terms, extra)
    if not reason:
        return []
    bad = _bad_segments(headline, original, resume, terms, extra) or [(headline, reason)]
    return [f'The headline part "{part}" cannot be used: {why}. Replace it using words exactly as the sources '
            "spell them." for part, why in bad]


def _check_skills(skills: list[str], resume: MasterResume, notes: list[str]) -> list[str]:
    real = {s.casefold() for s in resume.skills}
    kept: list[str] = []
    for skill in skills:
        if skill.casefold() in real:
            kept.append(skill)
        else:
            notes.append(f"Removed skill not in your resume: {skill}.")
    return kept


def _split_items(text: str) -> list[str]:
    """Items separated by semicolons, ignoring semicolons inside brackets."""
    items, depth, current = [], 0, ""
    for ch in text:
        depth += (ch == "(") - (ch == ")")
        if ch == ";" and depth <= 0:
            items.append(current)
            current = ""
        else:
            current += ch
    return [i.strip() for i in [*items, current] if i.strip()]


def _in_order(drafted: list[TailoredLine], originals: list[str]) -> list[TailoredLine]:
    """The drafted lines that point at a real line, once each, then any that were left out."""
    kept: dict[int, TailoredLine] = {}
    for line in drafted:
        if 0 <= line.source < len(originals):
            kept.setdefault(line.source, line)
    missing = [TailoredLine(source=i, text=t) for i, t in enumerate(originals) if i not in kept]
    return [*kept.values(), *missing]


def _check_highlights(drafted: list[TailoredLine], originals: list[str], allowed: set[str], terms: list[str],
                      notes: list[str]) -> list[TailoredLine]:
    checked = []
    for line in _in_order(drafted, originals):
        reason = _problem(line.text, allowed, terms)
        if not reason and ":" not in line.text:
            reason = "it lost its label"
        if reason and line.text != originals[line.source]:
            notes.append(f"Kept your original highlight: {reason}.")
            line = TailoredLine(source=line.source, text=originals[line.source])
        checked.append(line)
    return checked


def _check_competencies(drafted: list[TailoredLine], originals: list[str], resume: MasterResume, facts: str,
                        terms: list[str], notes: list[str]) -> list[TailoredLine]:
    """Category names stay as written; every item must come from the resume or the confirmed facts."""
    known = {_norm(s) for s in resume.skills}
    known |= {_norm(i) for line in originals for i in _split_items(line.partition(":")[2])}
    facts = _norm(facts)
    checked = []
    for line in _in_order(drafted, originals):
        original = originals[line.source]
        label = original.partition(":")[0]
        items = []
        for item in _split_items(line.text.partition(":")[2]):
            if item in _split_items(original.partition(":")[2]):
                items.append(item)  # the person's own wording is always fine
            elif _banned_term(item, terms) or not (_norm(item) in known or _has_phrase(_norm(item), facts)):
                notes.append(f"Removed competency not in your resume: {item}.")
            else:
                items.append(item)
        text = f"{label}: {'; '.join(items)}" if items else original
        checked.append(TailoredLine(source=line.source, text=text))
    return checked


def tone_problems(draft: Draft) -> list[str]:
    """Eager phrases and admitted gaps in the cover letter, worded as problems the writer can fix."""
    body = _norm(" ".join([draft.letter.greeting, *draft.letter.paragraphs, draft.letter.sign_off]))
    return [
        *[f'The cover letter says "{p}". Use plain, specific wording instead.'
          for p in EAGER_PHRASES if _has_phrase(p, body)],
        *[f'The cover letter says "{p}", which points out a gap. Remove that and write only about strengths.'
          for p in GAP_PHRASES if _has_phrase(p, body)],
    ]


def repetition_problems(draft: Draft) -> list[str]:
    """Numbers the summary and the highlights both give, worded as a problem the writer can fix."""
    highlights = " ".join(h.text for h in draft.content.highlights)
    shared = sorted(numbers_in(draft.content.summary) & numbers_in(highlights))
    if len(shared) < 2:
        return []
    return [f"The summary repeats numbers the highlights already give ({', '.join(shared)}). Take them out of "
            "the summary."]


def _check_letter(
    letter: CoverLetter, allowed: set[str], terms: list[str], notes: list[str]
) -> CoverLetter:
    kept: list[str] = []
    for paragraph in letter.paragraphs:
        if _problem(paragraph, allowed, terms):
            notes.append("Removed a cover letter paragraph that mentioned something not in your resume.")
        else:
            kept.append(paragraph)
    greeting = _letter_line(letter.greeting, DEFAULT_GREETING, "greeting", allowed, terms, notes)
    sign_off = _letter_line(letter.sign_off, DEFAULT_SIGN_OFF, "sign-off", allowed, terms, notes)
    return letter.model_copy(update={"paragraphs": kept, "greeting": greeting, "sign_off": sign_off})


def _letter_line(text: str, default: str, what: str, allowed: set[str], terms: list[str],
                 notes: list[str]) -> str:
    """The drafted greeting or sign-off, or a standard one when it is too long or not supported."""
    if len(text) > LETTER_LINE_CHARS:
        notes.append(f"Used a standard {what}: the drafted one was too long.")
        return default
    if _problem(text, allowed, terms):
        notes.append(f"Used a standard {what}: the drafted one mentioned something not in your resume.")
        return default
    return text


def code_check(
    draft: Draft, resume: MasterResume, profile: SearchProfile, headline: str = "",
    sections: Sections | None = None,
) -> tuple[Draft, list[str]]:
    """Return a corrected copy of the draft and the note lines for notes.md."""
    sections = sections or Sections()
    terms = profile.do_not_claim
    facts = confirmed_facts(profile.positioning)
    extra = _extra_sources(profile, sections)
    allowed = _resume_numbers(resume) | numbers_in(extra)
    notes: list[str] = []
    content = TailoredContent(
        headline=_check_headline(draft.content.headline, headline, resume, terms, notes, extra),
        summary=_check_summary(draft.content.summary, resume, allowed, terms, notes),
        roles=_check_roles(draft.content.roles, resume, terms, notes),
        skills=_check_skills(draft.content.skills, resume, notes),
        highlights=_check_highlights(draft.content.highlights, sections.highlights, allowed, terms, notes),
        competencies=_check_competencies(draft.content.competencies, sections.competencies, resume, facts, terms,
                                         notes),
    )
    letter = _check_letter(draft.letter, allowed, terms, notes)
    return draft.model_copy(update={"content": content, "letter": letter}), notes
