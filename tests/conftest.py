"""Shared test setup. Runs before any test module imports the agent's code."""
import os

# Tests must give the same results on every machine, whatever is in the user's
# settings.toml (D-076): point the agent at a settings file that doesn't exist.
os.environ["RESEARCH_AGENT_SETTINGS"] = os.path.join(os.path.dirname(__file__), "no-settings.toml")
