"""Delvio, the AI research agent (Python package: research_agent, D-101).

Researches a topic on the web, writes a sourced report, and stores what it
read in a knowledge base (RAG) so follow-up questions can be answered.

Sub-packages (each is built in the phase shown):
    tools      - Phase 1: web search and page fetching
    agent      - Phase 2: planner and the agent loop
    report     - Phase 3: analysis and report writing
    knowledge  - Phase 4: chunking, embeddings and the ChromaDB store
    qa         - Phase 5: answering follow-up questions with RAG
    api        - Phase 6: FastAPI server used by the React frontend
"""
