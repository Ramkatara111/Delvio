"""Measure answer accuracy on questions with known answers (Phase 7, D-073).

The retrieval evaluation (knowledge/evaluation.py, D-048) checks that the
right passage is FOUND. This one checks the whole answer, as a user sees it:

- correct:   the answer states the known fact (its "gold" words, case ignored),
- grounded:  the passages the answer cites contain that fact too, so the
             answer isn't right by luck or from Gemini's own memory,
- "I don't know": questions the saved research can't answer must get no
             answer, both far-off ones ("capital of Australia?") and
             near-topic ones ("CEO of OpenAI?", where retrieval finds related
             passages about DeepSeek's CEO),
- failed:    Gemini errors are counted apart: they say nothing about accuracy.

Costs about 1 Gemini call per answerable or near-topic question; far-off
questions need none (nothing relevant is found).

    report = evaluate_answers(load_questions(), ask=lambda q: answer_question(q, kb=kb))
    print(format_answer_report(report))
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass, field

from research_agent.knowledge.evaluation import answers
from research_agent.qa.answer import FAILED, Answer


@dataclass
class AnswerResult:
    """How the agent did on one question."""

    question: str
    kind: str                     # "answerable", "near_topic" or "unanswerable"
    answer: str                   # the answer's sentences joined ("" = no answer)
    reason: str                   # Answer.reason ("" if answered)
    correct: bool = False         # answerable: states the gold fact; others: said "I don't know"
    grounded: bool = False        # answerable: the cited passages contain the gold fact
    unverified: int = 0           # sentences with a number not found in their cited passages
    citations: int = 0            # distinct sources cited
    tricky: str = ""

    @property
    def failed(self) -> bool:
        return self.reason == FAILED


@dataclass
class AnswerReport:
    results: list[AnswerResult] = field(default_factory=list)

    def of(self, kind: str) -> list[AnswerResult]:
        return [r for r in self.results if r.kind == kind]

    def share(self, kind: str, test: Callable[[AnswerResult], bool]) -> float:
        """Share of the questions of one kind (Gemini failures left out) that pass `test`."""
        counted = [r for r in self.of(kind) if not r.failed]
        return sum(test(r) for r in counted) / len(counted) if counted else 0.0

    def to_dict(self) -> dict:
        return {"results": [asdict(r) for r in self.results]}


def cited_text(answer: Answer) -> str:
    """The text of every passage whose source the answer cites."""
    cited_urls = {source.url for source in answer.sources}
    return "\n".join(p.text for p in answer.passages if p.url in cited_urls)


def judge(question: str, kind: str, answer: Answer, gold: list[list[str]] | None = None,
          tricky: str = "") -> AnswerResult:
    """Score one answer. Pure: no search, no Gemini call."""
    result = AnswerResult(
        question=question, kind=kind, answer=" ".join(s.text for s in answer.sentences),
        reason=answer.reason, tricky=tricky,
        unverified=sum(bool(s.unverified) for s in answer.sentences),
        citations=len(answer.sources),
    )
    if kind == "answerable":
        result.correct = answer.answered and answers(result.answer, gold or [])
        result.grounded = result.correct and answers(cited_text(answer), gold or [])
    else:
        result.correct = not answer.answered and not result.failed     # "I don't know"
    return result


def evaluate_answers(questions: dict, ask: Callable[[str], Answer], limit: int | None = None,
                     progress: Callable[[str], None] = lambda message: None) -> AnswerReport:
    """Ask every question of the set and judge the answers.

    `ask(question) -> Answer` is the Q&A to test (tests pass a fake). `limit`
    keeps only the first N answerable questions, to save quota.
    """
    todo = [("answerable", item["question"], item["gold"], item.get("tricky", ""))
            for item in questions["answerable"][:limit]]
    todo += [("near_topic", q, None, "") for q in questions.get("near_topic", [])]
    todo += [("unanswerable", q, None, "") for q in questions.get("unanswerable", [])]
    report = AnswerReport()
    for i, (kind, question, gold, tricky) in enumerate(todo, start=1):
        progress(f"[{i}/{len(todo)}] {question}")
        report.results.append(judge(question, kind, ask(question), gold, tricky))
    return report


def format_answer_report(report: AnswerReport) -> str:
    """The report as readable text: one line per question, then the totals."""
    marks = {True: "ok", False: "MISS"}
    lines = []
    for r in report.results:
        if r.failed:
            mark = "FAILED"
        elif r.kind == "answerable":
            mark = marks[r.correct] + ("" if r.grounded or not r.correct else " (not in cited passages)")
        else:
            mark = "ok (I don't know)" if r.correct else "MISS (answered)"
        extra = f"   ({r.tricky})" if r.tricky else ""
        lines.append(f"{mark:<30} [{r.kind}] {r.question}{extra}")
        if r.kind != "answerable" and r.answer:
            lines.append(f"{'':<30}   answered: {r.answer[:140]}")
        elif r.kind == "answerable" and not r.correct and not r.failed:
            lines.append(f"{'':<30}   answer: {r.answer[:140] or '(none: ' + r.reason + ')'}")

    answerable = report.of("answerable")
    failed = sum(r.failed for r in report.results)
    lines.append("")
    if answerable:      # a group with no questions (e.g. --limit 0) gets no line, not a "0%"
        lines.append(
            f"answerable ({len(answerable)}): correct {report.share('answerable', lambda r: r.correct):.0%}, "
            f"grounded in the cited passages {report.share('answerable', lambda r: r.grounded):.0%}, "
            f"sentences marked 'check' {sum(r.unverified for r in answerable)}")
    for kind, label in (("near_topic", "near-topic"), ("unanswerable", "unanswerable")):
        if report.of(kind):
            lines.append(f"{label} ({len(report.of(kind))}): \"I don't know\" "
                         f"{report.share(kind, lambda r: r.correct):.0%}")
    if failed:
        lines.append(f"Gemini failed on {failed} question(s); they are left out of the shares above.")
    return "\n".join(lines)
