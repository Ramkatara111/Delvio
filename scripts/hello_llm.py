"""Hello LLM: send one prompt to Gemini and print the reply.

The very first "does the brain switch on?" test of the project.
Run it from the project root:

    .\\.venv\\Scripts\\python.exe -m scripts.hello_llm
    .\\.venv\\Scripts\\python.exe -m scripts.hello_llm "Your own question here"

This is a learning script, not part of the agent. The real, reusable LLM
client (with retries and fallback) is built in Phase 1.
"""
import sys
import time

from google import genai

from research_agent import config

DEFAULT_PROMPT = "In two short sentences, explain what an AI agent is to a beginner."


def ask_gemini(prompt: str, model: str = config.GEMINI_MODEL) -> str:
    """Send `prompt` to a Gemini model and return its text reply."""
    client = genai.Client(api_key=config.get_api_key("GEMINI_API_KEY"))
    response = client.models.generate_content(model=model, contents=prompt)

    # usage_metadata says how many tokens (pieces of words) were used.
    # Free tiers limit tokens per minute/day, so it is good to see them.
    usage = response.usage_metadata
    if usage is not None:
        print(f"[tokens] prompt: {usage.prompt_token_count}, reply: {usage.candidates_token_count}")
    return response.text


def main() -> int:
    """Run the script; return 0 on success, 1 on failure (the exit code)."""
    prompt = " ".join(sys.argv[1:]) or DEFAULT_PROMPT
    print(f"[model]  {config.GEMINI_MODEL}")
    print(f"[prompt] {prompt}\n")

    start = time.time()
    try:
        reply = ask_gemini(prompt)
    except config.MissingAPIKeyError as error:
        print(f"Setup problem: {error}")
        return 1
    except Exception as error:  # any API/network error: show it, minus the key
        message = str(error).replace(config.get_api_key("GEMINI_API_KEY"), "***")
        print(f"Gemini call failed ({type(error).__name__}): {message}")
        return 1

    print(f"[time]   {time.time() - start:.1f}s\n")
    print(reply)
    return 0


if __name__ == "__main__":
    sys.exit(main())
