"""The four agents and the LangGraph workflow (PR-05)."""

import os

# CrewAI sends telemetry by default. Off before anything imports it.
os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
os.environ.setdefault("OTEL_SDK_DISABLED", "true")
