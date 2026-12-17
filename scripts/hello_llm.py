"""Hello LLM: send one prompt to Gemini and print the reply.

Run it from the project root:

    .\\.venv\\Scripts\\python.exe -m scripts.hello_llm
    .\\.venv\\Scripts\\python.exe -m scripts.hello_llm "Your own question here"

It uses the project's LLMClient (research_agent/llm.py), so it gets the same
retries and fallback model as the real agent.
"""
import sys

from research_agent import config
from research_agent.llm import LLMClient, LLMError

DEFAULT_PROMPT = "In two short sentences, explain what an AI agent is to a beginner."


def main() -> int:
    """Run the script; return 0 on success, 1 on failure (the exit code)."""
    prompt = " ".join(sys.argv[1:]) or DEFAULT_PROMPT
    print(f"[models] {config.GEMINI_MODEL} (fallback: {config.GEMINI_FALLBACK_MODEL})")
    print(f"[prompt] {prompt}\n")

    try:
        answer = LLMClient().generate(prompt)
    except (config.MissingAPIKeyError, LLMError) as error:
        print(f"Failed: {error}")
        return 1

    for failure in answer.failures:
        print(f"[retry]  {failure}")
    print(f"[answer from] {answer.model}")
    print(f"[tokens] prompt: {answer.prompt_tokens}, reply: {answer.reply_tokens}")
    print(f"[time]   {answer.seconds:.1f}s, {answer.attempts} attempt(s)\n")
    print(answer.text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
