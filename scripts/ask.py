r"""Ask a question about the saved research - the same as `.\agent ask` (D-056).

    .\.venv\Scripts\python.exe -m scripts.ask "Who founded DeepSeek?"
    .\.venv\Scripts\python.exe -m scripts.ask --chat

Kept so the commands in older notes still work; the code lives in
research_agent/cli.py (see `.\agent ask --help`).
"""
import sys

from research_agent.cli import main

if __name__ == "__main__":
    sys.exit(main(["ask", *sys.argv[1:]]))
