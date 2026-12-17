"""Tests for research_agent.knowledge.evaluation (retrieval quality, D-048)."""
from research_agent.knowledge.evaluation import (
    EvalReport, QuestionResult, answers, load_questions, rank_of_answer,
)
from research_agent.knowledge.store import SearchHit


def hit(text: str, *similar: str) -> SearchHit:
    return SearchHit(text=text, score=0.5, type="note", url="u", title="", other_urls=[], metadata={},
                     similar=[hit(s) for s in similar])


def test_answers_needs_every_word_of_one_alternative() -> None:
    gold = [["v3", "5.576"], ["v3", "5.6m"]]
    assert answers("DeepSeek-V3 cost $5.576M.", gold)
    assert answers("DEEPSEEK V3 COST ~$5.6M", gold)
    assert not answers("DeepSeek R1 cost $5.6M.", gold)          # right number, wrong model


def test_rank_counts_grouped_near_duplicates() -> None:
    gold = [["tata"]]
    hits = [hit("Mahindra sells EVs."), hit("Car makers compete.", "Tata Motors leads."), hit("Tata again.")]
    assert rank_of_answer(hits, gold) == 2
    assert rank_of_answer([hit("nothing")], gold) is None


def test_hit_rate_and_mrr() -> None:
    report = EvalReport([QuestionResult("a", 1, 0.9), QuestionResult("b", 2, 0.8),
                         QuestionResult("c", 4, 0.7), QuestionResult("d", None, 0.6)])
    assert (report.hit_at(1), report.hit_at(3), report.hit_at(8)) == (0.25, 0.5, 0.75)
    assert report.mrr == (1 + 0.5 + 0.25 + 0) / 4


def test_the_question_file_is_well_formed() -> None:
    questions = load_questions()
    assert len(questions["answerable"]) >= 20 and questions["unanswerable"]
    for item in questions["answerable"]:
        assert item["question"].endswith("?")
        assert item["gold"] and all(alternative and all(word.strip() for word in alternative)
                                    for alternative in item["gold"])
