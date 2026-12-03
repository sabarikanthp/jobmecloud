"""Quality rules for tailored documents: facts the writer sees, the sections it tailors, and what code enforces."""

import io
import json
from datetime import date, datetime, timezone

import docx

from docx_fixtures import make_resume_docx
from fakes import NOW, FakeProvider, add_job, draft_json_for_fixture, ready_profile, setup_profile
from jobmecloud.applydocs.check import code_check, headline_problems, repetition_problems, tone_problems
from jobmecloud.applydocs.content import CoverLetter, Draft, TailoredContent, TailoredLine, original_content
from jobmecloud.applydocs.make_docs import make_docs
from jobmecloud.applydocs.render import render_plain_cover_letter, render_resume
from jobmecloud.applydocs.sections import Sections, confirmed_facts, read_sections
from jobmecloud.applydocs.tailor import draft_documents, self_check
from jobmecloud.config.profile import MasterResume, ResumeRole, SearchProfile, UserProfile, save_search, save_user
from jobmecloud.db.models import Job
from jobmecloud.llm.pricing import CostTracker
from jobmecloud.resumes.docx_text import iter_paragraph_objects, iter_paragraphs
from jobmecloud.resumes.mapping import MappedParagraph, ResumeMapping, role_keys
from jobmecloud.resumes.store import add_resume

RESUME = MasterResume(
    summary="Engineer since 2018 working on enterprise systems.",
    skills=["Python", "SQL"],
    roles=[ResumeRole(employer="Northwind Labs", title="Chief Technology Officer", start="2021", end="2025",
                      bullets=["Set architecture standards across the company.", "Cut costs 20%"])],
)
POSITIONING = (
    "Target: leadership roles. Title is not a reason to skip.\n\n"
    "Additional confirmed experience (use at this strength, no higher):\n"
    "- Used the event sourcing pattern to modernize the platform for 40 teams."
)
SECTIONS = Sections(
    highlights=["Team growth: grew the team from 4 to 15.", "Delivery: 30% faster releases."],
    competencies=["Leadership: Hiring; Identity (SSO; OAuth); Roadmaps", "Technology: Python; Git"],
    other_text="Staff Engineer; Platform Lead from Jan 2023",
)
ORIGINAL_HEADLINE = "Engineering Leader | Data Platforms"


def job(**kw):
    return Job(**{"employer": "Contoso", "title": "Director, Enterprise Architecture", "origin": "scout",
                  "status": "New", "first_seen_at": datetime.now(timezone.utc), "description": "D", **kw})


def draft(headline="", summary=RESUME.summary, paragraphs=("I set standards.",), sign_off="Sincerely,",
          highlights=(), competencies=(), gaps=()):
    content = original_content(RESUME, headline)
    content.summary = summary
    content.highlights = [TailoredLine(source=s, text=t) for s, t in highlights]
    content.competencies = [TailoredLine(source=s, text=t) for s, t in competencies]
    return Draft(content=content,
                 letter=CoverLetter(greeting="Dear Hiring Manager,", paragraphs=list(paragraphs), sign_off=sign_off),
                 changes=[], gaps=list(gaps))


def check(d, sections=SECTIONS, profile=None):
    profile = profile or SearchProfile(positioning=POSITIONING)
    return code_check(d, RESUME, profile, ORIGINAL_HEADLINE, sections)


# ---------------------------------------------------------------- the name appears once


def letter_texts(sign_off, name="Jordan Example", paragraphs=("Body.",)):
    letter = CoverLetter(greeting="Hi,", paragraphs=list(paragraphs), sign_off=sign_off)
    out = render_plain_cover_letter(letter, UserProfile(name=name), date(2026, 1, 2))
    return [p.text for p in iter_paragraphs(out)]


def test_a_name_in_the_sign_off_is_not_printed_twice():
    for sign_off in ["Warm regards, Jordan Example", "Warm regards,\nJordan Example", "Warm regards, Jordan",
                     "Warm regards, jordan example."]:
        assert letter_texts(sign_off)[-2:] == ["Warm regards,", "Jordan Example"], sign_off


def test_a_sign_off_that_is_only_the_name_becomes_a_standard_one():
    assert letter_texts("Jordan Example")[-2:] == ["Sincerely,", "Jordan Example"]


def test_a_closing_paragraph_that_is_only_the_name_is_left_out():
    assert letter_texts("Sincerely,", paragraphs=("Body.", "Jordan Example")).count("Jordan Example") == 2
    # once in the letterhead, once under the sign-off


# ---------------------------------------------------------------- what the writer is told


def test_confirmed_facts_start_at_their_heading():
    facts = confirmed_facts(POSITIONING)
    assert facts.startswith("Additional confirmed experience") and "event sourcing" in facts
    assert "Title is not a reason" not in facts
    assert confirmed_facts("I am strong at delivery.") == "I am strong at delivery."


def test_writer_and_checker_see_confirmed_facts_and_other_resume_text():
    p = FakeProvider(replies=[json.dumps(json.loads(draft().model_dump_json())), '{"problems": []}'])
    profile = SearchProfile(positioning=POSITIONING)
    d = draft_documents(p, "m", job=job(), profile=profile, resume=RESUME, user=UserProfile(name="Jordan Example"),
                        tone="direct", feedback=None, costs=CostTracker({}, 0), sections=SECTIONS)
    self_check(p, "m", draft=d, resume=RESUME, profile=profile, costs=CostTracker({}, 0), sections=SECTIONS)
    for call in p.calls:
        prompt = call["messages"][0]["content"]
        assert "event sourcing" in prompt and "Staff Engineer; Platform Lead from Jan 2023" in prompt
        assert "Team growth: grew the team from 4 to 15." in prompt
    writing = p.calls[0]["messages"][0]["content"]
    assert "Do not write the person's name" in writing and "Sign off with the name" not in writing
    assert "gaps" in writing and "delighted" in writing
    assert "Never mention a gap" in writing and "say so briefly and honestly" not in writing


def test_a_letter_that_points_out_a_gap_is_sent_back():
    for sentence in ["To be upfront, I know databases less well.", "I have not run a data warehouse.",
                     "My experience is lighter in retrieval."]:
        problems = tone_problems(draft(paragraphs=(sentence,)))
        assert len(problems) == 1 and "points out a gap" in problems[0], sentence


# ---------------------------------------------------------------- headline


def headline(text):
    out, notes = check(draft(headline=text))
    return out.content.headline == text


def test_headline_may_name_a_discipline_whose_words_are_all_in_the_resume():
    assert headline("Enterprise Architecture | Data Platforms")
    assert headline("Platform Modernization | Engineering Leader") is False   # "platforms" is not "modernization"
    assert headline("Enterprise Systems Architecture")


def test_headline_still_cannot_assemble_a_title_or_use_new_words():
    for bad in ["Chief Enterprise Architect", "Principal Technology Officer", "Blockchain Architecture"]:
        assert headline(bad) is False, bad


# ---------------------------------------------------------------- facts, highlights and competencies


def test_numbers_from_confirmed_facts_are_allowed_in_the_summary_and_letter():
    out, _ = check(draft(summary="Modernized platforms for 40 teams.", paragraphs=("I helped 40 teams.",)))
    assert out.content.summary == "Modernized platforms for 40 teams."
    assert out.letter.paragraphs == ["I helped 40 teams."]


def test_highlights_are_reordered_checked_and_never_lost():
    out, notes = check(draft(highlights=[(1, "Delivery: 90% faster releases."), (9, "Made up: x")]))
    assert [(h.source, h.text) for h in out.content.highlights] == [
        (1, "Delivery: 30% faster releases."), (0, "Team growth: grew the team from 4 to 15.")]
    assert any("highlight" in n for n in notes)


def test_a_highlight_naming_a_do_not_claim_term_is_reverted():
    profile = SearchProfile(do_not_claim=["Kubernetes"])
    out, _ = check(draft(highlights=[(0, "Team growth: ran Kubernetes for the team.")]), profile=profile)
    assert out.content.highlights[0].text == SECTIONS.highlights[0]


def test_competencies_keep_their_names_and_only_known_items():
    out, notes = check(draft(competencies=[
        (1, "Technology: Git; Rust; SQL"),
        (0, "Architecture: Identity (SSO; OAuth); Hiring"),
    ]))
    assert [c.text for c in out.content.competencies] == [
        "Technology: Git; SQL", "Leadership: Identity (SSO; OAuth); Hiring"]
    assert any("Rust" in n for n in notes)


def test_an_item_from_the_confirmed_facts_may_be_a_competency():
    out, _ = check(draft(competencies=[(0, "Leadership: event sourcing pattern; Hiring")]))
    assert out.content.competencies[0].text == "Leadership: event sourcing pattern; Hiring"


def test_gaps_survive_the_code_check():
    assert check(draft(gaps=["5+ years managing architects"]))[0].gaps == ["5+ years managing architects"]


# ---------------------------------------------------------------- tone


def test_eager_phrases_are_reported():
    problems = tone_problems(draft(paragraphs=("I was DELIGHTED to see this.", "Thank you so much.")))
    assert len(problems) == 2 and "delighted" in problems[0] and "thank you so much" in problems[1]
    assert tone_problems(draft()) == []


# ---------------------------------------------------------------- sections of a resume file


def sectioned_docx() -> bytes:
    doc = docx.Document()
    doc.add_paragraph("Jordan Example")
    doc.add_paragraph("SELECTED IMPACT")
    for label, body in [("Team growth:", " grew the team."), ("Delivery:", " faster releases.")]:
        p = doc.add_paragraph()
        p.add_run(label).bold = True
        p.add_run(body)
    doc.add_paragraph("CORE COMPETENCIES")
    for label, body in [("Leadership:", " Hiring; Roadmaps"), ("Technology:", " Python; Git")]:
        p = doc.add_paragraph()
        p.add_run(label).bold = True
        p.add_run(body)
    doc.add_paragraph("PROFESSIONAL EXPERIENCE")
    doc.add_paragraph("Staff Engineer; Platform Lead from Jan 2023")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def sectioned_mapping(data) -> ResumeMapping:
    labels = {0: "contact", 6: "skills", 7: "skills"}
    return ResumeMapping(paragraphs=[MappedParagraph(index=p.index, text=p.text, label=labels.get(p.index, "keep"))
                                     for p in iter_paragraphs(data)])


def test_sections_are_found_by_their_headings():
    data = sectioned_docx()
    s = read_sections(sectioned_mapping(data))
    assert s.highlights == ["Team growth: grew the team.", "Delivery: faster releases."]
    assert s.competencies == ["Leadership: Hiring; Roadmaps", "Technology: Python; Git"]
    assert "Staff Engineer; Platform Lead from Jan 2023" in s.other_text
    assert "Jordan Example" not in s.other_text and "Team growth" not in s.other_text


def test_a_resume_without_those_headings_has_no_sections():
    data = make_resume_docx()
    s = read_sections(ResumeMapping(paragraphs=[MappedParagraph(index=p.index, text=p.text, label="keep")
                                                for p in iter_paragraphs(data)]))
    assert s.highlights == [] and s.competencies == []


def test_rendered_sections_keep_the_bold_label():
    data = sectioned_docx()
    content = TailoredContent(headline="", summary="", roles=[], skills=[],
                              highlights=[TailoredLine(source=1, text="Releases: now weekly."),
                                          TailoredLine(source=0, text="Team growth: grew the team.")],
                              competencies=[TailoredLine(source=1, text="Technology: Git"),
                                            TailoredLine(source=0, text="Leadership: Roadmaps")])
    paras = iter_paragraph_objects(docx.Document(io.BytesIO(render_resume(data, sectioned_mapping(data), content))))
    assert [p.text for p in paras[2:4]] == ["Releases: now weekly.", "Team growth: grew the team."]
    assert [p.text for p in paras[5:7]] == ["Technology: Git", "Leadership: Roadmaps"]
    assert [(r.text, bool(r.bold)) for r in paras[2].runs] == [("Releases:", True), (" now weekly.", False)]


# ---------------------------------------------------------------- the whole pipeline


def test_make_docs_revises_eager_wording_and_reports_gaps(data_dir, engine):
    setup_profile(data_dir)
    from docx_fixtures import FIXTURE_READING
    from fakes import fixture_mapping
    add_resume(data_dir, name="Main", filename="cv.docx", data=make_resume_docx(), reading=FIXTURE_READING,
               mapping=fixture_mapping(), make_default=True, now=NOW)
    save_user(data_dir, UserProfile(name="Jordan Example"))
    save_search(data_dir, SearchProfile(positioning=POSITIONING))
    eager = json.loads(draft_json_for_fixture())
    eager["letter"]["paragraphs"] = ["I was delighted to see this role."]
    eager["gaps"] = ["Five years managing architects."]
    p = FakeProvider(replies=[json.dumps(eager), '{"problems": []}', json.dumps(eager)])
    r = make_docs(data_dir, engine, add_job(engine), provider=p, model="m", costs=CostTracker({}, 0),
                  counter=lambda d: 1, now=NOW)
    assert len(p.calls) == 3 and "delighted" in p.calls[2]["messages"][0]["content"].split("<problems>")[1]
    notes = (r.folder / "notes.md").read_text(encoding="utf-8")
    assert "Not shown for this job: Five years managing architects." in notes
    assert "still says" in notes                       # the revision did not remove it, so the person is told
    assert "Gaps to check: Five years managing architects." in r.note
    assert role_keys(FIXTURE_READING)                  # the reading was used as stored


# ---------------------------------------------------------------- a rejected headline


def test_one_unsupported_phrase_does_not_bring_the_old_headline_back():
    out, notes = check(draft(headline="Enterprise Architecture | Blockchain Guru | Data Platforms"))
    assert out.content.headline == "Enterprise Architecture | Data Platforms"
    assert any("Blockchain Guru" in n for n in notes)


def test_the_old_headline_returns_when_the_first_phrase_is_unsupported():
    out, notes = check(draft(headline="Blockchain Guru | Enterprise Architecture | Data Platforms"))
    assert out.content.headline == ORIGINAL_HEADLINE
    assert any("Blockchain Guru" in n for n in notes)


def test_headline_problems_name_the_phrase_so_the_writer_can_fix_it():
    problems = headline_problems(draft(headline="Blockchain Guru | Data Platforms"), RESUME,
                                 SearchProfile(positioning=POSITIONING), ORIGINAL_HEADLINE, SECTIONS)
    assert len(problems) == 1 and "Blockchain Guru" in problems[0]
    assert headline_problems(draft(headline="Enterprise Architecture | Data Platforms"), RESUME,
                             SearchProfile(positioning=POSITIONING), ORIGINAL_HEADLINE, SECTIONS) == []


def test_make_docs_asks_for_a_better_headline_and_says_when_one_was_changed(data_dir, engine):
    ready_profile(data_dir)
    bad = json.loads(draft_json_for_fixture())
    bad["content"]["headline"] = "Blockchain Guru | Data Platforms"
    p = FakeProvider(replies=[json.dumps(bad), '{"problems": []}', json.dumps(bad)])
    r = make_docs(data_dir, engine, add_job(engine), provider=p, model="m", costs=CostTracker({}, 0),
                  counter=lambda d: 1, now=NOW)
    assert len(p.calls) == 3 and "Blockchain Guru" in p.calls[2]["messages"][0]["content"].split("<problems>")[1]
    assert "Kept your original headline" in r.note and "Blockchain Guru" in r.note
    assert "1 page, same as your resume. " in r.note


# ---------------------------------------------------------------- highlight focus and repetition


def test_the_prompt_puts_the_job_discipline_first_and_forbids_repeating_numbers():
    p = FakeProvider(replies=[draft().model_dump_json()])
    draft_documents(p, "m", job=job(), profile=SearchProfile(), resume=RESUME, user=UserProfile(name="J"),
                    tone="direct", feedback=None, costs=CostTracker({}, 0), sections=SECTIONS)
    prompt = p.calls[0]["messages"][0]["content"]
    assert "The first highlight is about the main discipline of this job" in prompt
    assert "supported by a bullet you keep" in prompt
    assert "Do not repeat in the summary the numbers the highlights give" in prompt


def test_a_summary_repeating_the_highlight_numbers_is_reported():
    highlights = [(0, "Cost: 30% lower costs."), (1, "Recovery: restored service in 90 minutes.")]
    repeated = draft(summary="Cut costs 30% and restored service in 90 minutes.", highlights=highlights)
    problems = repetition_problems(repeated)
    assert len(problems) == 1 and "30%" in problems[0] and "90" in problems[0]
    assert repetition_problems(draft(summary="25 years; cut costs 30%.", highlights=highlights)) == []
    assert repetition_problems(draft(summary="Cut costs 30% in 90 days.")) == []  # no highlights to repeat


def test_make_docs_asks_the_writer_to_remove_repeated_numbers(data_dir, engine):
    setup_profile(data_dir)
    add_resume(data_dir, name="Main", filename="cv.docx", data=sectioned_docx(), reading=RESUME,
               mapping=sectioned_mapping(sectioned_docx()).model_copy(update={"role_keys": role_keys(RESUME)}),
               make_default=True, now=NOW)
    save_user(data_dir, UserProfile(name="Jordan Example"))
    d = draft(summary="Grew teams from 4 to 15.", highlights=[(0, "Team growth: grew the team from 4 to 15.")])
    reply = d.model_dump_json()
    p = FakeProvider(replies=[reply, '{"problems": []}', reply])
    make_docs(data_dir, engine, add_job(engine), provider=p, model="m", costs=CostTracker({}, 0),
              counter=lambda d: 1, now=NOW)
    assert len(p.calls) == 3
    assert "repeats numbers" in p.calls[2]["messages"][0]["content"].split("<problems>")[1]
