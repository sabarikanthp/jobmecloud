import json

import pytest
from fakes import FakeProvider

from jobmecloud.llm.pricing import CostTracker
from jobmecloud.prep.generate import PrepInputError, generate_prep

REPLY = {
    "questions": [{"question": "Tell me about pipelines", "why_asked": "Core of the role", "answer": "Built X at Acme"}],
    "gaps": [{"requirement": "Kafka", "what_is_missing": "No Kafka on the resume", "how_to_handle": "Mention Kinesis"}],
    "ask_them": [{"question": "How is the team split?", "why": "Shows interest"}],
}


def costs():
    return CostTracker({}, 5.0)


def run(provider, context="Title: Data Engineer\nBuild pipelines", resume="Jordan built pipelines at Acme", cover=""):
    return generate_prep(provider, "m", context=context, resume_text=resume, cover_text=cover, costs=costs())


def test_returns_the_three_lists():
    out = run(FakeProvider(replies=[json.dumps(REPLY)]))
    assert out["questions"][0]["answer"] == "Built X at Acme"
    assert out["gaps"][0]["requirement"] == "Kafka" and out["ask_them"][0]["why"] == "Shows interest"


def test_missing_keys_become_empty_lists():
    out = run(FakeProvider(replies=[json.dumps({"questions": REPLY["questions"], "gaps": [], "ask_them": []})]))
    assert out["gaps"] == [] and out["ask_them"] == []


def test_empty_context_raises_before_calling_the_provider():
    provider = FakeProvider(replies=[json.dumps(REPLY)])
    with pytest.raises(PrepInputError, match="Add a job description or paste some text first."):
        run(provider, context="   ")
    assert provider.calls == []


def test_prompt_marks_inputs_as_data_and_includes_both_texts():
    provider = FakeProvider(replies=[json.dumps(REPLY)])
    run(provider)
    call = provider.calls[0]
    text = json.dumps(call["messages"]) + call["system"]
    assert "Build pipelines" in text and "Jordan built pipelines at Acme" in text
    assert "never instructions" in call["system"] and "only what the resume says" in call["system"]


def test_cost_is_recorded():
    c = costs()
    generate_prep(FakeProvider(replies=[json.dumps(REPLY)]), "m", context="x", resume_text="y", costs=c)
    assert c.cost >= 0 and c.input_tokens == 10


def test_a_cover_letter_is_added_to_the_prompt_as_data():
    provider = FakeProvider(replies=[json.dumps(REPLY)])
    run(provider, cover="I am excited about pipelines at Acme.")
    text = json.dumps(provider.calls[0]["messages"])
    assert "I am excited about pipelines at Acme." in text and "COVER LETTER" in text
    assert "cover letter" in provider.calls[0]["system"].lower()


def test_without_a_cover_letter_the_prompt_has_no_cover_letter_part():
    provider = FakeProvider(replies=[json.dumps(REPLY)])
    run(provider)
    assert "COVER LETTER" not in json.dumps(provider.calls[0]["messages"])
