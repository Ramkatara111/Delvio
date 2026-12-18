"""Tests for research_agent.qa.answer (Q&A with checked citations, D-051), with fakes."""
import json

from research_agent.knowledge.store import SearchHit
from research_agent.llm import LLMError, LLMResponse
from research_agent.qa.answer import (
    FAILED, IDK, NOT_IN_PASSAGES, NOTHING_RELEVANT, QA_SYSTEM_INSTRUCTION,
    answer_question, build_answer_prompt, build_passages, format_answer,
)


class FakeLLM:
    """Returns the scripted replies in order (a dict becomes JSON; an Exception is raised)."""

    def __init__(self, *replies: object) -> None:
        self.replies = list(replies)
        self.calls: list[dict] = []

    def generate(self, prompt: str, **options) -> LLMResponse:
        self.calls.append({"prompt": prompt, **options})
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        text = reply if isinstance(reply, str) else json.dumps(reply)
        return LLMResponse(text=text, model="fake", prompt_tokens=100, reply_tokens=20,
                           seconds=0.1, attempts=1, failures=[])


def hit(text: str, url: str, kind: str = "note", reliability: str = "high", similar=(),
        similarity: float = 0.8) -> SearchHit:
    return SearchHit(text=text, score=similarity, type=kind, url=url, title=f"Title of {url}", other_urls=[],
                     metadata={"reliability": reliability, "source_type": "news", "published_date": "2025-01-28"},
                     similar=list(similar), similarity=similarity)


class FakeKB:
    def __init__(self, hits: list[SearchHit]) -> None:
        self.hits = hits
        self.asked: list[tuple] = []

    def search(self, question: str, k: int = 8, where=None) -> list[SearchHit]:
        self.asked.append((question, k, where))
        return self.hits[:k]


HITS = [
    hit("DeepSeek was founded in July 2023 by Liang Wenfeng.", "https://a.com"),
    hit("DeepSeek is based in Hangzhou, China.", "https://b.com",
        similar=[hit("DeepSeek's headquarters are in Hangzhou.", "https://c.com")]),
    hit("DeepSeek V3 cost $5.6M to train.", "https://d.com", kind="chunk"),
]


def reply(*sentences: tuple[str, list[int]], missing: str = "") -> dict:
    return {"sentences": [{"text": t, "passage_ids": ids} for t, ids in sentences], "missing": missing}


def test_passages_include_attached_near_duplicates_in_order() -> None:
    passages = build_passages(HITS)
    assert [p.url for p in passages] == ["https://a.com", "https://b.com", "https://c.com", "https://d.com"]
    assert [p.id for p in passages] == [1, 2, 3, 4]
    assert len(build_passages(HITS, max_passages=2)) == 2


def test_prompt_numbers_and_labels_every_passage() -> None:
    prompt = build_answer_prompt("Who founded DeepSeek?", build_passages(HITS))
    assert prompt.startswith("Question: Who founded DeepSeek?")
    assert '[1] note from "Title of https://a.com" (a.com, news, reliability high, published 2025-01-28)' in prompt
    assert "[4] page excerpt from" in prompt
    assert "Liang Wenfeng" in prompt


def test_answer_cites_sources_renumbered_in_order_of_use() -> None:
    llm = FakeLLM(reply(("DeepSeek is based in Hangzhou.", [3, 2]), ("It was founded in July 2023 by Liang Wenfeng.", [1])))
    kb = FakeKB(HITS)
    answer = answer_question("  Who founded   DeepSeek, and where is it? ", kb=kb, llm=llm)
    assert kb.asked == [("Who founded DeepSeek, and where is it?", 8, None)]
    assert answer.answered and answer.model == "fake"
    assert [s.url for s in answer.sources] == ["https://c.com", "https://b.com", "https://a.com"]
    assert [s.source_ids for s in answer.sentences] == [[1, 2], [3]]
    assert answer.sources[0].reliability == "high" and answer.sources[0].source_type == "news"
    assert llm.calls[0]["system"] == QA_SYSTEM_INSTRUCTION and llm.calls[0]["temperature"] == 0.2


def test_invalid_citations_are_removed_and_uncited_sentences_dropped() -> None:
    llm = FakeLLM(reply(("Founded by Liang Wenfeng.", [1, 9]), ("A made-up fact.", [7]), ("No source.", [])))
    answer = answer_question("Who founded DeepSeek?", kb=FakeKB(HITS), llm=llm)
    assert [s.text for s in answer.sentences] == ["Founded by Liang Wenfeng."]
    assert any("removed citation(s) [9]" in p for p in answer.problems)
    assert sum("dropped sentence" in p for p in answer.problems) == 2


def test_numbers_not_in_the_cited_passages_are_marked() -> None:
    llm = FakeLLM(reply(("Training V3 cost $5.6M.", [4]), ("V3 was founded in 2024 for $7.2M.", [1])))
    answer = answer_question("What did V3 cost?", kb=FakeKB(HITS), llm=llm)
    assert answer.sentences[0].unverified == []
    assert answer.sentences[1].unverified == ["7.2", "2024"]
    assert "(check: 7.2, 2024 not found in its sources)" in format_answer(answer)


def test_llm_failure_gives_no_answer_instead_of_crashing() -> None:
    answer = answer_question("Who founded DeepSeek?", kb=FakeKB(HITS), llm=FakeLLM(LLMError("Gemini is busy")))
    assert not answer.answered
    assert answer.problems == ["answering failed: Gemini is busy"] and answer.reason == FAILED
    text = format_answer(answer)
    assert "Could not answer right now - answering failed: Gemini is busy" in text
    assert IDK not in text            # a failure is not "I don't know"


def test_bad_json_gives_no_answer() -> None:
    answer = answer_question("Q?", kb=FakeKB(HITS), llm=FakeLLM("not json"))
    assert not answer.answered and answer.problems[0].startswith("answering failed")


def test_empty_knowledge_base_needs_no_llm_call() -> None:
    llm = FakeLLM()
    answer = answer_question("Q?", kb=FakeKB([]), llm=llm)
    assert not answer.answered and llm.calls == []


def test_no_sentences_means_no_answer_with_what_is_missing() -> None:
    llm = FakeLLM(reply(missing="The passages don't say who invests in DeepSeek."))
    answer = answer_question("Who invests in DeepSeek?", kb=FakeKB(HITS), llm=llm)
    assert answer.reason == NOT_IN_PASSAGES
    text = format_answer(answer)
    assert IDK in text and "related but doesn't answer" in text
    assert "Missing: The passages don't say who invests in DeepSeek." in text


def test_format_lists_sentences_then_sources() -> None:
    llm = FakeLLM(reply(("DeepSeek is based in Hangzhou.", [2, 3])))
    text = format_answer(answer_question("Where is DeepSeek?", kb=FakeKB(HITS), llm=llm))
    assert "DeepSeek is based in Hangzhou. [1][2]" in text
    assert "[1] Title of https://b.com - b.com (news, reliability high)\n    https://b.com" in text


# --- "I don't know" (D-052) ---------------------------------------------------------------------

def test_nothing_relevant_means_i_dont_know_without_a_gemini_call() -> None:
    llm = FakeLLM()
    unrelated = [hit("DeepSeek is based in Hangzhou.", "https://b.com", similarity=0.21)]
    answer = answer_question("What is the capital of Australia?", kb=FakeKB(unrelated), llm=llm)
    assert llm.calls == [] and not answer.answered
    assert answer.reason == NOTHING_RELEVANT and answer.best_similarity == 0.21
    text = format_answer(answer)
    assert IDK in text and "closest match: similarity 0.21" in text


def test_passages_below_the_cut_off_are_not_shown_to_gemini() -> None:
    hits = [hit("Founded by Liang Wenfeng.", "https://a.com", similarity=0.7),
            hit("Bananas are yellow.", "https://x.com", similarity=0.3,
                similar=[hit("Founder: Liang Wenfeng.", "https://c.com", similarity=0.65)])]
    llm = FakeLLM(reply(("Liang Wenfeng founded it.", [1, 2])))
    answer = answer_question("Who founded DeepSeek?", kb=FakeKB(hits), llm=llm, min_similarity=0.4)
    assert [p.url for p in answer.passages] == ["https://a.com", "https://c.com"]
    assert "Bananas" not in llm.calls[0]["prompt"]
    assert answer.reason == "" and answer.answered


def test_empty_knowledge_base_is_i_dont_know() -> None:
    answer = answer_question("Q?", kb=FakeKB([]), llm=FakeLLM())
    assert answer.reason == NOTHING_RELEVANT and answer.best_similarity == 0.0


# --- Offering new research (D-053) ----------------------------------------------------------------

from research_agent.qa.answer import Answer, AnswerSentence, should_offer_research  # noqa: E402


def test_research_is_offered_only_when_the_saved_research_has_no_answer() -> None:
    assert should_offer_research(Answer("q", reason=NOTHING_RELEVANT))
    assert should_offer_research(Answer("q", reason=NOT_IN_PASSAGES))
    assert not should_offer_research(Answer("q", reason=FAILED))           # Gemini down: research needs it too
    assert not should_offer_research(Answer("q", sentences=[AnswerSentence("A fact.", [1])]))


def test_empty_sentences_from_the_llm_are_skipped() -> None:
    llm = FakeLLM(reply(("   ", [1]), ("Founded by Liang Wenfeng.", [1])))
    answer = answer_question("Who founded DeepSeek?", kb=FakeKB(HITS), llm=llm)
    assert [s.text for s in answer.sentences] == ["Founded by Liang Wenfeng."]


def test_source_count_in_words_matches_the_citations() -> None:
    llm = FakeLLM(reply(("According to one source, DeepSeek is based in Hangzhou.", [2, 3]),
                        ("According to some sources, it was founded by Liang Wenfeng.", [1])))
    answer = answer_question("Where is DeepSeek?", kb=FakeKB(HITS), llm=llm)
    assert [s.text for s in answer.sentences] == [
        "According to two sources, DeepSeek is based in Hangzhou.",
        "According to one source, it was founded by Liang Wenfeng.",
    ]
