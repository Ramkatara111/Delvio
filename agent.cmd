@echo off
rem Shortcut for the research agent's command line (D-056): .\agent research "topic" / .\agent ask "question"
"%~dp0.venv\Scripts\python.exe" -m research_agent %*
