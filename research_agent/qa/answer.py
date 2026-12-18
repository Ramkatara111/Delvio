"""Answer a follow-up question from the knowledge base: the "AG" in RAG (D-051).

    from research_agent.qa.answer import answer_question, format_answer
    answer = answer_question("Who founded DeepSeek?")
    print(format_answer(answer))

Steps:
1. Retrieve: the most relevant notes and chunks (`KnowledgeBase.search`).
2. Number them as "passages" [1], [2]... (near-duplicates attached to a
   result become passages too, so the LLM sees every version, D-047).
3. One LLM call writes the answer, citing passage numbers for every sentence.
4. Code checks the answer: citations must name a real passage, and every
   number in a sentence must appear in the passages it cites (like D-040).
5. The cited passages' sources are numbered [1], [2]... in order of first use.

"I don't know" (D-052): passages below `QA_MIN_SIMILARITY` aren't about the
question and are left out; if none is left, the answer is "I don't know from
the saved research" without a Gemini call. Questions close to the research
but not answered by it score like answerable ones, so for those Gemini decides
(it returns no sentences).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from urllib.parse import urlparse

from pydantic import BaseModel, ValidationError

from research_agent import config
from research_agent.llm import LLMClient, LLMError
from research_agent.report.verify import unverified_numbers
from research_agent.report.wording import match_source_count

logger = logging.getLogger(__name__)


# --- Results -------------------------------------------------------------------------

@dataclass
class Passage:
    """One retrieved note or chunk, numbered for the LLM."""

    id: int
    text: str
    url: str
    title: str
    type: str                   # "note" (a fact the agent wrote down) or "chunk" (page text)
    similarity: float           # cosine similarity with the question
    metadata: dict = field(default_factory=dict)
    other_urls: list[str] = field(default_factory=list)


@dataclass
class AnswerSource:
    """A source cited in the answer, numbered in order of first citation."""

    id: int
    url: str
    title: str
    reliability: str
    source_type: str
    other_urls: list[str] = field(default_factory=list)


@dataclass
class AnswerSentence:
    """One sentence of the answer with the numbers of its sources."""

    text: str
    source_ids: list[int]
    unverified: list[str] = field(default_factory=list)   # numbers not found in its passages


@dataclass
class Answer:
    """The answer to one question, with its sources and how it was made."""

    question: str
    sentences: list[AnswerSentence] = field(default_factory=list)
    sources: list[AnswerSource] = field(default_factory=list)
    passages: list[Passage] = field(default_factory=list)   # what the LLM was shown
    missing: str = ""                                        # what the passages don't say (LLM)
    problems: list[str] = field(default_factory=list)       # removed citations, errors
    model: str = ""
    best_similarity: float = 0.0                             # closest saved item to the question
    # Why there is no answer: NOTHING_RELEVANT, NOT_IN_PASSAGES or FAILED ("" if answered).
    reason: str = ""
    # What the user typed, if `question` is a rewritten follow-up (conversation.py, D-054).
    asked: str = ""

    @property
    def answered(self) -> bool:
        return bool(self.sentences)


NOTHING_RELEVANT = "nothing_relevant"   # no saved item is about the question (no Gemini call)
NOT_IN_PASSAGES = "not_in_passages"     # related research found, but it doesn't answer (Gemini said so)
FAILED = "failed"                       # Gemini failed: not the same as "I don't know"

IDK = "I don't know from the saved research."


# --- LLM instructions ----------------------------------------------------------------

class _LLMSentence(BaseModel):
    text: str                   # one sentence, no [n] markers
    passage_ids: list[int]      # the passages that state it


class _LLMAnswer(BaseModel):
    sentences: list[_LLMSentence]
    missing: str                # what the question asks that the passages don't say, or ""


QA_SYSTEM_INSTRUCTION = """You answer questions using ONLY numbered passages
from saved web research. Rules:
- Use only facts stated in the passages. Never add outside knowledge, even
  if you know the answer.
- Answer directly in 1 to 6 sentences (more only if the question asks for a
  list or an explanation). For each sentence give the numbers of the
  passages that state it in passage_ids; don't write [n] in the text.
- Keep names, numbers and dates exactly as the passages give them.
- Passages can be about something related but different, e.g. another model
  with a similar name (V3 vs R1) or another year. Use only passages that are
  really about what the question asks.
- If passages disagree, say so and give each version with its passages.
- If a fact comes only from passages rated "low" reliability, word it as a
  claim ("According to one source, ...").
- If the passages don't answer the question, return no sentences.
- In `missing`, say briefly what the question asks that the passages don't
  answer, or "" if nothing is missing.
- Write in English."""


def site(url: str) -> str:
    """The website of a URL, e.g. 'reuters.com'."""
    host = urlparse(url).netloc.lower()
    return host.removeprefix("www.")


def build_passages(
    hits: list, max_passages: int = config.QA_MAX_PASSAGES, min_similarity: float = 0.0,
) -> list[Passage]:
    """Number the search results, each followed by its attached near-duplicates;
    items less similar to the question than `min_similarity` are left out."""
    passages: list[Passage] = []
    for hit in hits:
        for item in (hit, *hit.similar):
            if item.similarity < min_similarity:
                continue
            if len(passages) >= max_passages:
                return passages
            passages.append(Passage(
                id=len(passages) + 1, text=item.text, url=item.url, title=item.title, type=item.type,
                similarity=item.similarity, metadata=dict(item.metadata), other_urls=list(item.other_urls),
            ))
    return passages


def describe_passage(passage: Passage) -> str:
    """The label shown to the LLM above a passage's text."""
    meta = passage.metadata
    kind = "note" if passage.type == "note" else "page excerpt"
    details = [site(passage.url) or "unknown site"]
    if meta.get("source_type"):
        details.append(str(meta["source_type"]))
    if meta.get("reliability"):
        details.append(f'reliability {meta["reliability"]}')
    if meta.get("published_date"):
        details.append(f'published {meta["published_date"]}')
    return f'[{passage.id}] {kind} from "{passage.title}" ({", ".join(details)})'


def build_answer_prompt(question: str, passages: list[Passage]) -> str:
    """The prompt: the question, then every passage with its number and label."""
    blocks = [f"{describe_passage(p)}\n{p.text}" for p in passages]
    return f"Question: {question}\n\nPassages:\n\n" + "\n\n".join(blocks)


# --- Answering -----------------------------------------------------------------------

def answer_question(
    question: str,
    kb=None,
    llm: LLMClient | None = None,
    k: int = config.RETRIEVAL_TOP_K,
    where: dict | None = None,
    min_similarity: float = config.QA_MIN_SIMILARITY,
) -> Answer:
    """Answer `question` from the knowledge base, with checked citations.

    Never raises for LLM problems: they are recorded in `problems` and the
    answer has no sentences.
    """
    question = " ".join(question.split())
    answer = Answer(question=question)
    if kb is None:
        from research_agent.knowledge.store import KnowledgeBase   # loads ChromaDB (slow)
        kb = KnowledgeBase()
    hits = kb.search(question, k=k, where=where)
    answer.best_similarity = max((h.similarity for hit in hits for h in (hit, *hit.similar)), default=0.0)
    answer.passages = build_passages(hits, min_similarity=min_similarity)
    if not answer.passages:
        # Nothing saved is about this question: say so without spending a Gemini call.
        answer.reason = NOTHING_RELEVANT
        logger.info("no answer for %r: best similarity %.2f is below %.2f (no LLM call)",
                    question, answer.best_similarity, min_similarity)
        return answer

    llm = llm or LLMClient()
    try:
        response = llm.generate(
            build_answer_prompt(question, answer.passages),
            system=QA_SYSTEM_INSTRUCTION,
            temperature=config.QA_TEMPERATURE,
            response_schema=_LLMAnswer,
        )
        llm_answer = _LLMAnswer.model_validate_json(response.text)
    except (LLMError, ValidationError) as error:
        answer.problems.append(f"answering failed: {error}")
        answer.reason = FAILED
        logger.warning("answering %r failed: %s", question, error)
        return answer
    answer.model = response.model
    answer.missing = " ".join(llm_answer.missing.split())
    check_answer(answer, llm_answer)
    if not answer.answered:
        answer.reason = NOT_IN_PASSAGES
    logger.info("answered %r: %d sentence(s), %d source(s), %d passage(s) shown, %d problem(s)",
                question, len(answer.sentences), len(answer.sources), len(answer.passages), len(answer.problems))
    for problem in answer.problems:
        logger.debug("   %s", problem)
    return answer


def check_answer(answer: Answer, llm_answer: _LLMAnswer) -> None:
    """Keep sentences with valid citations, check their numbers, number the sources."""
    by_id = {p.id: p for p in answer.passages}
    source_ids: dict[str, int] = {}          # url -> source number, in order of first citation
    for sentence in llm_answer.sentences:
        text = " ".join(sentence.text.split())
        if not text:
            continue
        valid = [pid for pid in dict.fromkeys(sentence.passage_ids) if pid in by_id]
        invalid = sorted({pid for pid in sentence.passage_ids if pid not in by_id})
        if invalid:
            answer.problems.append(f"removed citation(s) {invalid} to passages that don't exist: {text[:80]}")
        if not valid:
            answer.problems.append(f"dropped sentence without a valid citation: {text[:80]}")
            continue
        cited = [by_id[pid] for pid in valid]
        numbers = []
        for passage in cited:
            if passage.url not in source_ids:
                source_ids[passage.url] = len(source_ids) + 1
                answer.sources.append(AnswerSource(
                    id=source_ids[passage.url], url=passage.url, title=passage.title,
                    reliability=str(passage.metadata.get("reliability", "")),
                    source_type=str(passage.metadata.get("source_type", "")),
                    other_urls=passage.other_urls,
                ))
            numbers.append(source_ids[passage.url])
        source_numbers = sorted(set(numbers))
        text = match_source_count(text, len(source_numbers))     # "one source" must cite one (C-022)
        answer.sentences.append(AnswerSentence(
            text=text,
            source_ids=source_numbers,
            unverified=unverified_numbers(text, "\n".join(p.text for p in cited)),
        ))


# --- Showing an answer ---------------------------------------------------------------

def should_offer_research(answer: Answer) -> bool:
    """True if new web research could help: the saved research has no answer.

    Not after a Gemini failure: research needs Gemini too, and the research
    may well contain the answer (D-053).
    """
    return not answer.answered and answer.reason in (NOTHING_RELEVANT, NOT_IN_PASSAGES)



def format_answer(answer: Answer) -> str:
    """The answer as plain text: sentences with [n], then the numbered sources."""
    lines = [f"Q: {answer.question}", ""]
    if answer.asked and answer.asked != answer.question:
        lines = [f"Q: {answer.asked}", f"   (understood as: {answer.question})", ""]
    if answer.reason == FAILED:
        problem = next((p for p in answer.problems if p.startswith("answering failed")), "unknown error")
        lines.append(f"Could not answer right now - {problem}")
        return "\n".join(lines)
    if answer.reason == NOTHING_RELEVANT:
        lines.append(IDK)
        lines.append(f"Nothing in it is about this question (closest match: similarity {answer.best_similarity:.2f}).")
        return "\n".join(lines)
    if answer.reason == NOT_IN_PASSAGES:
        lines.append(IDK)
        lines.append("The closest saved research is related but doesn't answer this question.")
        if answer.missing:
            lines.append(f"Missing: {answer.missing}")
        return "\n".join(lines)
    for sentence in answer.sentences:
        cites = "".join(f"[{n}]" for n in sentence.source_ids)
        check = f"  (check: {', '.join(sentence.unverified)} not found in its sources)" if sentence.unverified else ""
        lines.append(f"{sentence.text} {cites}{check}")
    if answer.missing:
        lines += ["", f"Not covered by the saved research: {answer.missing}"]
    lines += ["", "Sources:"]
    for source in answer.sources:
        rating = ", ".join(x for x in (source.source_type, source.reliability and f"reliability {source.reliability}") if x)
        lines.append(f"[{source.id}] {source.title} - {site(source.url)}" + (f" ({rating})" if rating else ""))
        lines.append(f"    {source.url}")
        for other in source.other_urls:
            lines.append(f"    also at {other}")
    return "\n".join(lines)
