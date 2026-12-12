"""Evidence IDs are assigned here, in code, never by a model: E1, E2, ... per investigation."""

from trace_nexus.agents.prompts import data_block
from trace_nexus.schemas.shared import Claim, Evidence
from trace_nexus.tools.findings import Finding


class EvidenceBook:
    def __init__(self, items: list[Evidence] | None = None) -> None:
        self._items: list[Evidence] = list(items or [])

    @property
    def items(self) -> list[Evidence]:
        return list(self._items)

    @property
    def ids(self) -> set[str]:
        return {e.id for e in self._items}

    def add(self, findings: list[Finding]) -> list[Evidence]:
        """The Evidence for each finding, new or already in the book (same kind, source, text)."""
        added = []
        for finding in findings:
            same = next(
                (
                    e
                    for e in self._items
                    if (e.kind, e.source, e.summary)
                    == (finding.kind, finding.source, finding.summary)
                ),
                None,
            )
            if same is None:
                same = Evidence(id=f"E{len(self._items) + 1}", **finding.model_dump())
                self._items.append(same)
            added.append(same)
        return added

    def render(self, items: list[Evidence] | None = None) -> str:
        lines = [
            f"[{e.id}] ({e.kind}) {e.summary} | source: {e.source}" for e in (items or self._items)
        ]
        return data_block("evidence", "\n".join(lines) or "(no evidence)")


def check_citations(claims: list[Claim], known_ids: set[str]) -> list[Claim]:
    """Drop evidence IDs that don't exist, then claims left citing nothing."""
    kept = []
    for claim in claims:
        ids = [i for i in claim.evidence_ids if i in known_ids]
        if ids:
            kept.append(Claim(text=claim.text, evidence_ids=ids))
    return kept
