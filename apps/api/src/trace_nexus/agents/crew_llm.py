"""A CrewAI custom LLM whose every call goes through the gateway's complete() (task=behavioral).

complete() returns a schema instance, so the wrapper asks for AgentText ({"text": ...}) and hands
the text to CrewAI. The model has no native tool calling here, so CrewAI uses its text format
(Thought / Action / Action Input, or Final Answer). The gateway can't pass stop sequences, so the
wrapper cuts a reply at "Observation:" itself, before the model can invent a tool result.

The wrapper never raises into CrewAI: CrewAI retries errors that look like rate limits, which would
spend gateway calls unseen. On a GatewayError, or after MAX_CALLS calls, it returns a final answer
that ends the crew and records why in `error_code`.
"""

from typing import Any

from crewai import BaseLLM

from trace_nexus.agents.schemas import AgentText
from trace_nexus.llm.gateway import GatewayError, complete
from trace_nexus.schemas.enums import Task
from trace_nexus.schemas.shared import CallContext

MAX_CALLS = 4  # at most 4 of the investigation's 12 gateway calls
STOP_WORD = "\nObservation:"
STOP_ANSWER = "Thought: I have to stop here.\nFinal Answer: STOPPED"
FORMAT = (
    'Reply with JSON {"text": "..."}. Put in "text" exactly what the instructions below ask you '
    "to write: either Thought, Action and Action Input lines, or Thought and Final Answer lines. "
    "Never write an Observation yourself; the tool's result will be given to you."
)
ROLES = {"system", "user", "assistant"}


def _text(content: Any) -> str:
    if isinstance(content, list):  # multimodal parts
        return "\n".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
    return "" if content is None else str(content)


def _to_gateway(messages: str | list[Any]) -> list[dict[str, str]]:
    if isinstance(messages, str):
        messages = [{"role": "user", "content": messages}]
    converted = [
        {
            "role": m["role"] if m.get("role") in ROLES else "user",
            "content": _text(m.get("content")),
        }
        for m in messages
    ]
    return [{"role": "system", "content": FORMAT}, *converted]


class GatewayLLM(BaseLLM):
    ctx: CallContext
    context_window_size: int | None = 32_000  # avoids CrewAI's own summarizing calls
    calls: int = 0
    error_code: str | None = None

    def __init__(self, ctx: CallContext, **data: Any) -> None:
        # CrewAI checks the model name before field defaults apply, so it's passed here.
        super().__init__(model="trace-nexus-gateway", ctx=ctx, **data)

    def call(  # noqa: PLR0913 - CrewAI's signature
        self,
        messages: str | list[Any],
        tools: list[Any] | None = None,
        callbacks: list[Any] | None = None,
        available_functions: dict[str, Any] | None = None,
        from_task: Any = None,
        from_agent: Any = None,
        response_model: Any = None,
    ) -> str:
        if self.error_code is None and self.calls >= MAX_CALLS:
            self.error_code = "call_cap"
        if self.error_code:
            return STOP_ANSWER
        self.calls += 1
        try:
            reply = complete(Task.BEHAVIORAL, _to_gateway(messages), AgentText, self.ctx)
        except GatewayError as exc:
            self.error_code = exc.code
            return STOP_ANSWER
        return reply.text.split(STOP_WORD)[0].strip() or STOP_ANSWER  # empty would be re-asked

    def supports_function_calling(self) -> bool:
        return False

    def supports_stop_words(self) -> bool:
        return False
