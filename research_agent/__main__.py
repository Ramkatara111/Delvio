"""Lets the package run as a program: python -m research_agent research "topic" (D-056)."""
import sys

from research_agent.settings_file import SettingsError

try:
    from research_agent.cli import main    # imports config, which reads settings.toml
except SettingsError as error:
    print(f"Settings problem: {error}")
    sys.exit(2)

sys.exit(main())
