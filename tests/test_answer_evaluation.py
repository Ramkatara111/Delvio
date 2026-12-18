"""Tests for research_agent.qa.evaluation: answer accuracy on known questions (D-073)."""
from research_agent.knowledge.evaluation import load_questions
from research_agent.qa.answer import FAILED, NOT_IN_PASSAGES, NOTHING_RELEVANT, Answer, AnswerSentence, AnswerSource, Passage
from research_agent.qa.evaluation import evaluate_answers, format_answer_report, judge

GOLD = [["v3", "5.576"], ["v3", "5.6m"]]


def answer(text: str = "", passage: str = "", reason: str = "", unverified: list[str] | None = None) -> Answer:
    """An Answer citing one source whose passage says `passage` ("" text = no answer)."""
    result = Answer(question="q", reason=reason)
    if text:
        result.sentences = [AnswerSentence(text=text, source_ids=[1], unverified=unverified or [])]
        result.sources = [AnswerSource(id=1, url="https://a.com", title="A", reliability="high", source_type="news")]
    result.passages = [Passage(id=1, text=passage, url="https://a.com", title="A", type="note", similarity=0.8)]
    return result


def test_a_correct_answer_is_grounded_when_its_cited_passage_says_it() -> None:
    r = judge("V3 cost?", "answerable", answer("DeepSeek-V3 cost $5.576M.", "V3 training cost $5.576M"), GOLD)
    assert (r.correct, r.grounded, r.citations) == (True, True, 1)


def test_a_right_fact_missing_from_the_cited_passage_is_not_grounded() -> None:
    r = judge("V3 cost?", "answerable", answer("DeepSeek-V3 cost $5.6M.", "R1 was cheap."), GOLD)
    assert (r.correct, r.grounded) == (True, False)


def test_a_wrong_or_missing_answer_is_not_correct() -> None:
    assert not judge("V3 cost?", "answerable", answer("DeepSeek-R1 cost $6M.", "R1 cost $6M"), GOLD).correct
    assert not judge("V3 cost?", "answerable", answer(reason=NOT_IN_PASSAGES), GOLD).correct


def test_i_dont_know_is_correct_for_questions_the_research_cannot_answer() -> None:
    assert judge("CEO of OpenAI?", "near_topic", answer(reason=NOT_IN_PASSAGES)).correct
    assert judge("Capital of Australia?", "unanswerable", answer(reason=NOTHING_RELEVANT)).correct
    assert not judge("CEO of OpenAI?", "near_topic", answer("Liang Wenfeng is the CEO.", "x")).correct


def test_gemini_failures_are_counted_apart() -> None:
    questions = {"answerable": [{"question": "a", "gold": [["x"]]}, {"question": "b", "gold": [["y"]]}],
                 "near_topic": ["c"], "unanswerable": ["d"]}
    replies = {"a": answer("x is true", "x"), "b": answer(reason=FAILED), "c": answer("c is z", "z"),
               "d": answer(reason=NOTHING_RELEVANT)}
    asked = []

    def ask(question: str) -> Answer:
        asked.append(question)
        return replies[question]

    report = evaluate_answers(questions, ask=ask)
    assert asked == ["a", "b", "c", "d"]
    assert report.share("answerable", lambda r: r.correct) == 1.0       # "b" failed: left out
    text = format_answer_report(report)
    assert "FAILED" in text and "MISS (answered)" in text and "answered: c is z" in text
    assert "answerable (2): correct 100%, grounded in the cited passages 100%" in text
    assert "near-topic (1): \"I don't know\" 0%" in text and "unanswerable (1): \"I don't know\" 100%" in text
    assert "Gemini failed on 1 question(s)" in text


def test_limit_keeps_only_the_first_answerable_questions() -> None:
    questions = {"answerable": [{"question": q, "gold": [["x"]]} for q in "abc"]}
    report = evaluate_answers(questions, ask=lambda q: answer(reason=NOT_IN_PASSAGES), limit=2)
    assert [r.question for r in report.results] == ["a", "b"]


def test_the_question_file_has_near_topic_questions() -> None:
    questions = load_questions()
    assert len(questions["near_topic"]) >= 3 and len(questions["answerable"]) >= 20


def test_groups_without_questions_get_no_line() -> None:
    report = evaluate_answers({"answerable": [], "unanswerable": ["d"]}, ask=lambda q: answer(reason=NOTHING_RELEVANT))
    text = format_answer_report(report)
    assert "answerable (" not in text.replace("unanswerable (", "") and "near-topic" not in text
    assert "unanswerable (1): \"I don't know\" 100%" in text
