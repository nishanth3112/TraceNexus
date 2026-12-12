"""What every tool returns: findings, which agents turn into evidence with IDs.

Each tool is a LangChain StructuredTool with response_format="content_and_artifact": the content
is text for a model to read, the artifact is the list of Findings. A tool that raises
ToolException fails: its message is the text and there are no Findings. Agents call tools with
run_tool, which returns the Findings; the CrewAI crew calls them through an adapter.
"""

from collections.abc import Callable
from decimal import Decimal

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from trace_nexus.clients.etherscan import EtherscanError
from trace_nexus.schemas.enums import EvidenceKind

ADDRESS_PATTERN = r"^0x[0-9a-f]{40}$"


class Finding(BaseModel):
    """An Evidence item before it has an ID (docs/api_contracts.md section 3)."""

    kind: EvidenceKind
    summary: str
    source: str
    url: str | None = None


class AddressArgs(BaseModel):
    address: str = Field(pattern=ADDRESS_PATTERN, description="Lowercase 0x Ethereum address")


def make_tool(
    func: Callable[..., list[Finding]],
    args_schema: type[BaseModel],
    description: str,
    empty: str,
) -> StructuredTool:
    """Wrap `func` as a LangChain tool. `empty` is the text when it finds nothing."""

    def run(**kwargs: object) -> tuple[str, list[Finding]]:
        try:
            findings = func(**kwargs)
        except EtherscanError:
            return "Etherscan is unavailable right now; no data.", []
        return ("\n".join(f.summary for f in findings) or empty), findings

    return StructuredTool.from_function(
        func=run,
        name=func.__name__,
        description=description,
        args_schema=args_schema,
        response_format="content_and_artifact",
        handle_tool_error=True,
    )


def call_tool(tool: StructuredTool, **args: object) -> tuple[str, list[Finding], bool]:
    """Validate `args`, call the tool and return its text, its Findings and whether it failed."""
    message = tool.invoke({"type": "tool_call", "name": tool.name, "args": args, "id": tool.name})
    return str(message.content), list(message.artifact or []), message.status == "error"


def run_tool(tool: StructuredTool, **args: object) -> list[Finding]:
    return call_tool(tool, **args)[1]


def amount(value: str | int, decimals: int, symbol: str) -> str:
    """Base units as a readable amount: 250000000000, 6, USDT -> '250,000 USDT'."""
    number = Decimal(value).scaleb(-decimals).normalize()
    whole, _, fraction = f"{number:,f}".partition(".")
    return f"{whole}.{fraction} {symbol}" if fraction else f"{whole} {symbol}"
