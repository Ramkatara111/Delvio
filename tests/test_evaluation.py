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


# --- Running the evaluation (evaluate, format_report) ----------------------------------------

class FakeKB:
    """Answers each question with scripted hits; records what was asked."""

    def __init__(self, answers: dict[str, list[SearchHit]]) -> None:
        self.answers = answers
        self.asked: list[tuple[str, int]] = []

    def search(self, question: str, k: int = 8, **options) -> list[SearchHit]:
        self.asked.append((question, k))
        return self.answers.get(question, [])[:k]


def scored(text: str, similarity: float) -> SearchHit:
    return SearchHit(text=text, score=similarity, type="note", url="u", title="", other_urls=[], metadata={},
                     similarity=similarity)


def test_evaluate_finds_the_place_of_each_answer_and_scores_unanswerable_questions() -> None:
    from research_agent.knowledge.evaluation import evaluate, format_report

    kb = FakeKB({
        "Who founded DeepSeek?": [scored("Based in Hangzhou.", 0.7), scored("Founded by Liang Wenfeng.", 0.6)],
        "What did V3 cost?": [scored("R1 cost $6M.", 0.65)],
        "Capital of Australia?": [scored("Unrelated.", 0.2)],
    })
    questions = {
        "answerable": [
            {"question": "Who founded DeepSeek?", "gold": [["liang"]]},
            {"question": "What did V3 cost?", "gold": [["v3", "5.6m"]], "tricky": "V3 vs R1"},
        ],
        "unanswerable": ["Capital of Australia?"],
    }
    report = evaluate(kb, questions, k=8)
    assert [(r.rank, r.best_score) for r in report.results] == [(2, 0.7), (None, 0.65)]
    assert report.unanswerable_scores == {"Capital of Australia?": 0.2}
    assert ("Capital of Australia?", 1) in kb.asked          # unanswerable: only the best hit matters

    text = format_report(report)
    assert "    2  0.70  Who founded DeepSeek?" in text
    assert "    -  0.65  What did V3 cost?   (V3 vs R1)" in text
    assert "hit@1 0%   hit@3 50%   hit@8 50%   MRR 0.25   (2 questions)" in text
    assert "best score for unanswerable questions: 0.20 (lowest best score of answerable ones: 0.65)" in text


def test_evaluate_handles_a_question_with_no_results() -> None:
    from research_agent.knowledge.evaluation import evaluate

    report = evaluate(FakeKB({}), {"answerable": [{"question": "q", "gold": [["x"]]}]})
    assert (report.results[0].rank, report.results[0].best_score) == (None, 0.0)
    assert report.unanswerable_scores == {}
