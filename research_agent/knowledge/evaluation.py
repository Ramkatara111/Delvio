"""Measure retrieval quality on known questions (D-048).

For each question we know words that a correct result must contain ("gold").
We search and note at which place the first correct result appears:

- hit@1 / hit@3 / hit@8: share of questions answered by result 1 / the top 3 / the top 8,
- MRR ("mean reciprocal rank"): the average of 1/place (1st = 1, 2nd = 0.5,
  not found = 0), one number that rewards being near the top,
- for questions the knowledge base can't answer, the best score it still
  gives: this shows where an "I don't know" cut-off could go (Phase 5).

    report = evaluate(kb, load_questions())
    print(format_report(report))
"""
import json
from dataclasses import dataclass, field
from pathlib import Path

from research_agent.knowledge.store import KnowledgeBase, SearchHit

QUESTIONS_FILE = Path(__file__).with_name("eval_questions.json")


@dataclass
class QuestionResult:
    question: str
    rank: int | None            # place (1 = first) of the first correct result; None = not in the results
    best_score: float           # highest similarity (without bonus) among the results
    tricky: str = ""


@dataclass
class EvalReport:
    results: list[QuestionResult]
    unanswerable_scores: dict[str, float] = field(default_factory=dict)   # question -> best score

    def hit_at(self, k: int) -> float:
        """Share of questions with a correct result in the top k."""
        return sum(r.rank is not None and r.rank <= k for r in self.results) / len(self.results)

    @property
    def mrr(self) -> float:
        return sum(1 / r.rank for r in self.results if r.rank) / len(self.results)


def load_questions(path: Path = QUESTIONS_FILE) -> dict:
    """The question set: {"answerable": [{question, gold, tricky?}], "unanswerable": [question]}."""
    return json.loads(path.read_text(encoding="utf-8"))


def answers(text: str, gold: list[list[str]]) -> bool:
    """True if `text` contains every word of at least one gold alternative (case ignored)."""
    low = text.lower()
    return any(all(word.lower() in low for word in alternative) for alternative in gold)


def rank_of_answer(hits: list[SearchHit], gold: list[list[str]]) -> int | None:
    """Place (1-based) of the first hit that answers, counting its grouped near-duplicates."""
    for place, hit in enumerate(hits, start=1):
        if any(answers(text, gold) for text in [hit.text] + [s.text for s in hit.similar]):
            return place
    return None


def evaluate(kb: KnowledgeBase, questions: dict, k: int = 8, **search_options) -> EvalReport:
    """Search every question and record where the answer appears."""
    results = []
    for item in questions["answerable"]:
        hits = kb.search(item["question"], k=k, **search_options)
        results.append(QuestionResult(
            question=item["question"], rank=rank_of_answer(hits, item["gold"]),
            best_score=max((h.similarity for h in hits), default=0.0), tricky=item.get("tricky", ""),
        ))
    unanswerable = {}
    for question in questions.get("unanswerable", []):
        hits = kb.search(question, k=1, **search_options)
        unanswerable[question] = max((h.similarity for h in hits), default=0.0)
    return EvalReport(results, unanswerable)


def format_report(report: EvalReport) -> str:
    """The report as readable text."""
    lines = [f"{'place':>5}  {'best':>4}  question"]
    for r in report.results:
        place = str(r.rank) if r.rank else "-"
        lines.append(f"{place:>5}  {r.best_score:.2f}  {r.question}" + (f"   ({r.tricky})" if r.tricky else ""))
    lines += [
        "",
        f"hit@1 {report.hit_at(1):.0%}   hit@3 {report.hit_at(3):.0%}   hit@8 {report.hit_at(8):.0%}   "
        f"MRR {report.mrr:.2f}   ({len(report.results)} questions)",
    ]
    if report.unanswerable_scores:
        answerable_best = min(r.best_score for r in report.results)
        lines.append(f"best score for unanswerable questions: {max(report.unanswerable_scores.values()):.2f} "
                     f"(lowest best score of answerable ones: {answerable_best:.2f})")
    return "\n".join(lines)
