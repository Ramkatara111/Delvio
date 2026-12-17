"""Lets the package run as a program: python -m research_agent research "topic" (D-056)."""
import sys

from research_agent.cli import main

sys.exit(main())
