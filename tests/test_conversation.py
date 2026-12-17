"""Tests for research_agent.qa.conversation (follow-up questions, D-054), with fakes."""
from research_agent.llm import LLMError
from research_agent.qa.answer import format_answer
from research_agent.qa.conversation import REWRITE_SYSTEM_INSTRUCTION, Conversation
from tests.test_answer import HITS, FakeKB, FakeLLM, reply


def rewrite(question: str) -> dict:
    return {"standalone_question": question}


def test_the_first_question_needs_no_rewrite() -> None:
    llm, kb = FakeLLM(reply(("DeepSeek V3 is a language model.", [4]))), FakeKB(HITS)
    answer = Conversation(kb=kb, llm=llm).ask("What is DeepSeek V3?")
    assert len(llm.calls) == 1 and llm.calls[0]["system"] != REWRITE_SYSTEM_INSTRUCTION
    assert answer.question == answer.asked == "What is DeepSeek V3?"
    assert "understood as" not in format_answer(answer)


def test_a_follow_up_is_rewritten_before_searching_and_answering() -> None:
    llm = FakeLLM(reply(("DeepSeek V3 is a language model.", [4])),
                  rewrite("How much did it cost to train DeepSeek V3?"),
                  reply(("Training DeepSeek V3 cost $5.6M.", [4])))
    kb = FakeKB(HITS)
    chat = Conversation(kb=kb, llm=llm)
    chat.ask("What is DeepSeek V3?")
    answer = chat.ask("How much did it cost to train?")
    rewrite_call = llm.calls[1]
    assert rewrite_call["system"] == REWRITE_SYSTEM_INSTRUCTION and rewrite_call["temperature"] == 0.0
    assert "User: What is DeepSeek V3?" in rewrite_call["prompt"]
    assert "Assistant: DeepSeek V3 is a language model." in rewrite_call["prompt"]
    assert rewrite_call["prompt"].endswith("Latest question: How much did it cost to train?")
    assert kb.asked[-1][0] == "How much did it cost to train DeepSeek V3?"          # searched with the rewrite
    assert answer.asked == "How much did it cost to train?"
    assert "(understood as: How much did it cost to train DeepSeek V3?)" in format_answer(answer)
    assert [t.question for t in chat.turns] == ["What is DeepSeek V3?", "How much did it cost to train DeepSeek V3?"]


def test_a_failed_rewrite_falls_back_to_the_previous_question() -> None:
    llm = FakeLLM(reply(("DeepSeek V3 is a language model.", [4])), LLMError("Gemini is busy"),
                  reply(("Training DeepSeek V3 cost $5.6M.", [4])))
    kb = FakeKB(HITS)
    chat = Conversation(kb=kb, llm=llm)
    chat.ask("What is DeepSeek V3?")
    answer = chat.ask("How much did it cost?")
    assert answer.question == "How much did it cost? (follow-up to: What is DeepSeek V3?)"
    assert kb.asked[-1][0] == answer.question
    assert answer.problems[0] == "rewriting the follow-up failed: Gemini is busy"
    assert answer.answered


def test_an_empty_rewrite_also_falls_back() -> None:
    llm = FakeLLM(reply(("A fact.", [1])), rewrite("   "), reply(("Another fact.", [1])))
    chat = Conversation(kb=FakeKB(HITS), llm=llm)
    chat.ask("Who founded DeepSeek?")
    assert chat.ask("And where?").question == "And where? (follow-up to: Who founded DeepSeek?)"


def test_the_rewriter_sees_only_the_last_turns() -> None:
    replies = [reply(("Fact one.", [1]))]
    for i in range(2, 6):
        replies += [rewrite(f"Question {i}?"), reply((f"Fact {i}.", [1]))]
    llm = FakeLLM(*replies)
    chat = Conversation(kb=FakeKB(HITS), llm=llm, history_turns=2)
    for i in range(1, 6):
        chat.ask(f"Question {i}?")
    last_rewrite_prompt = llm.calls[-2]["prompt"]
    assert "User: Question 4?" in last_rewrite_prompt and "User: Question 3?" in last_rewrite_prompt
    assert "User: Question 2?" not in last_rewrite_prompt


def test_an_unanswered_turn_is_shown_as_no_answer_to_the_rewriter() -> None:
    llm = FakeLLM(reply(missing="Nothing about that."), rewrite("Where is DeepSeek based?"), reply(("Hangzhou.", [2])))
    chat = Conversation(kb=FakeKB(HITS), llm=llm)
    chat.ask("Who funds DeepSeek?")
    chat.ask("And where is it based?")
    assert "Assistant: (no answer found)" in llm.calls[1]["prompt"]


def test_replace_last_answer_keeps_what_was_asked() -> None:
    llm = FakeLLM(reply(missing="no"), reply(("Found it now.", [1])))
    chat = Conversation(kb=FakeKB(HITS), llm=llm)
    first = chat.ask("Who funds DeepSeek?")
    from research_agent.qa.answer import answer_question
    better = answer_question(first.question, kb=FakeKB(HITS), llm=llm)
    chat.replace_last_answer(better)
    assert chat.turns[-1].answer is better and better.asked == "Who funds DeepSeek?"


def test_a_failed_rewrite_of_a_new_subject_keeps_the_question_as_it_is() -> None:
    llm = FakeLLM(reply(("A fact.", [1])), LLMError("Gemini is busy"), reply(("Another fact.", [1])))
    chat = Conversation(kb=FakeKB(HITS), llm=llm)
    chat.ask("What is quantum computing?")
    answer = chat.ask("Who founded DeepSeek?")                      # nothing points back
    assert answer.question == "Who founded DeepSeek?"
    assert answer.problems[0] == "rewriting the follow-up failed: Gemini is busy"


def test_rewrite_can_be_skipped_for_a_new_subject() -> None:
    llm = FakeLLM(reply(("A fact.", [1])), reply(("Another fact.", [1])))
    chat = Conversation(kb=FakeKB(HITS), llm=llm)
    chat.ask("What is quantum computing?")
    chat.ask("DeepSeek", rewrite=False)
    assert len(llm.calls) == 2 and all(c["system"] != REWRITE_SYSTEM_INSTRUCTION for c in llm.calls)


def test_refers_back() -> None:
    from research_agent.qa.conversation import refers_back
    assert refers_back("How much did it cost?") and refers_back("and the R1 model") and refers_back("What about V3")
    assert not refers_back("Who founded DeepSeek?") and not refers_back("DeepSeek")
    assert not refers_back("Is Italy's ban still in place?")        # "it" only as a whole word
