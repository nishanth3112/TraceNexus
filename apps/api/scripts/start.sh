#!/bin/sh
# Container start: migrate, sync the RAG knowledge base, then serve. Runs from the repo root.
set -e
alembic -c apps/api/alembic.ini upgrade head
# Reruns skip unchanged files. A failure (e.g. Gemini down) must not keep the API from starting.
python -m trace_nexus.rag.knowledge ingest || echo "Knowledge base ingest failed; starting anyway" >&2
exec uvicorn trace_nexus.main:app --host 0.0.0.0 --port 8000
