import json

from jobmecloud.agents.jobscout.extract import Posting
from jobmecloud.agents.jobscout.rules import RuleResult
from jobmecloud.agents.jobscout.score import RUBRIC, score_job
from jobmecloud.config.profile import SearchProfile
from jobmecloud.llm.pricing import CostTracker
from fakes import FakeProvider


def post(**kw):
    base = dict(employer="Contoso Health, Inc.", title="Data Engineer", requisition_id=None, location=None,
                work_mode=None, pay_min=None, pay_max=None, posted_date=None, apply_url="https://c.example",
                description="d")
    return Posting(**{**base, **kw})


def test_score_job_clamps_and_maps():
    reply = json.dumps({"score": 130, "deal_breakers": [{"rule": "Requires security clearance", "passed": False, "note": "Needs TS"}],
                        "warnings": ["Onsite rules unclear"], "reasons": "Good fit", "gaps": "No Spark"})
    prof = SearchProfile(deal_breakers=["Requires security clearance"], warnings=["Onsite rules unclear"], do_not_claim=["Spark"])
    p = FakeProvider(replies=[reply])
    s = score_job(p, "m", post(), prof, None, CostTracker({}, 0))
    assert s.score == 100 and s.deal_breakers == [RuleResult("Requires security clearance", False, "Needs TS")]
    assert (s.warnings, s.reasons, s.gaps) == (["Onsite rules unclear"], "Good fit", "No Spark")
    prompt = p.calls[0]["messages"][0]["content"]
    for text in [RUBRIC, "Requires security clearance", "Onsite rules unclear", "Spark", "Data Engineer"]:
        assert text in prompt


def _score_of(raw):
    reply = json.dumps({"score": raw, "deal_breakers": [], "warnings": [], "reasons": "", "gaps": ""})
    return score_job(FakeProvider(replies=[reply]), "m", post(), SearchProfile(), None, CostTracker({}, 0)).score


def test_score_accepts_whole_number_floats_and_clamps():
    # The schema check already rejects fractions, bools and strings; 85.0 passes it as an integer.
    assert [_score_of(v) for v in (85, 85.0, -3.0, 130.0)] == [85, 85, 0, 100]
    assert type(_score_of(85.0)) is int


def test_score_keeps_only_profile_deal_breakers():
    reply = json.dumps({"score": 70, "warnings": [], "reasons": "", "gaps": "", "deal_breakers": [
        {"rule": "  requires   SECURITY clearance ", "passed": False, "note": "Needs TS"},
        {"rule": "Must love cats", "passed": False, "note": "Invented"},
        {"rule": "Requires security clearance", "passed": True, "note": "Repeat"},
    ]})
    prof = SearchProfile(deal_breakers=["Requires security clearance"])
    s = score_job(FakeProvider(replies=[reply]), "m", post(), prof, None, CostTracker({}, 0))
    assert s.deal_breakers == [RuleResult("Requires security clearance", False, "Needs TS")]


def _prompt_for(user):
    p = FakeProvider(replies=[json.dumps({"score": 80, "deal_breakers": [], "warnings": [], "reasons": "", "gaps": ""})])
    score_job(p, "m", post(), SearchProfile(), None, CostTracker({}, 0), user)
    return p.calls[0]["messages"][0]["content"], p.calls[0]["system"]


def test_what_the_person_told_about_themselves_is_given_to_the_score():
    from jobmecloud.config.profile import UserProfile
    prompt, system = _prompt_for(UserProfile(location="Baltimore, MD", fit_context=["US citizen", "Can obtain a Secret clearance"]))
    assert "Lives in: Baltimore, MD" in prompt and "- US citizen" in prompt and "- Can obtain a Secret clearance" in prompt
    assert "does not say" in system and "is true" in system  # unstated things are not gaps; their facts are true


def test_no_about_the_person_block_when_nothing_was_given():
    from jobmecloud.config.profile import UserProfile
    assert "About the person (" not in _prompt_for(UserProfile())[0]
    assert "About the person (" not in _prompt_for(None)[0]


def test_the_score_weighs_required_items_over_nice_to_haves():
    system = _prompt_for(None)[1]
    assert "nice to have" in system and "preferred" in system and "bonus" in system and "optional" in system
    assert "mainly from what the posting requires" in system and "marked as minor" in system
