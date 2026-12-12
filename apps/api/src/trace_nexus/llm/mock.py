"""LLM_MODE=mock: deterministic schema instances in place of a model call. No network, no key.

A factory registered with register_mock(schema, factory) answers for that schema, so PR-05 can
return realistic reports with valid evidence IDs. Otherwise a generic builder fills each required
field: the first enum value, "mock" for strings, a number's minimum (else 0), the shortest list,
None for optional fields. Defaults are kept. UUIDs are derived from the task and schema name.
"""

from collections.abc import Callable
from datetime import date, datetime
from enum import Enum
from types import UnionType
from typing import Any, Literal, Union, get_args, get_origin
from uuid import NAMESPACE_URL, UUID, uuid5

import annotated_types
from pydantic import BaseModel, ValidationError

from trace_nexus.llm.providers import ProviderResult
from trace_nexus.schemas.enums import Task

Factory = Callable[[list[dict[str, str]]], BaseModel]
_factories: dict[type[BaseModel], Factory] = {}
_SCALARS: dict[Any, Any] = {
    bool: False,
    str: "mock",
    datetime: "2026-01-01T00:00:00Z",
    date: "2026-01-01",
}


def register_mock(schema: type[BaseModel], factory: Factory) -> None:
    """In mock mode, answer calls for `schema` with factory(messages)."""
    _factories[schema] = factory


def _number(tp: type, metadata: list[Any]) -> int | float:
    for item in metadata:
        if isinstance(item, annotated_types.Ge):
            return item.ge
        if isinstance(item, annotated_types.Gt):
            return item.gt + 1 if tp is int else item.gt + 0.5
    return tp(0)


def _list(tp: Any, metadata: list[Any], seed: str) -> list[Any]:
    count = next((m.min_length for m in metadata if isinstance(m, annotated_types.MinLen)), 0)
    return [_value(get_args(tp)[0], [], f"{seed}.{i}") for i in range(count)]


def _value(tp: Any, metadata: list[Any], seed: str) -> Any:
    origin, args = get_origin(tp), get_args(tp)
    if origin in (Union, UnionType):
        return None if type(None) in args else _value(args[0], metadata, seed)
    if origin is Literal:
        return args[0]
    if origin in (list, dict):
        return _list(tp, metadata, seed) if origin is list else {}
    if tp in _SCALARS:
        return _SCALARS[tp]
    if tp in (int, float):
        return _number(tp, metadata)
    return _named(tp, seed)


def _named(tp: Any, seed: str) -> Any:
    if tp is UUID:
        return str(uuid5(NAMESPACE_URL, seed))
    if isinstance(tp, type) and issubclass(tp, Enum):
        return next(iter(tp)).value
    if isinstance(tp, type) and issubclass(tp, BaseModel):
        return _build(tp, seed)
    raise ValueError(f"the mock builder can't make {tp!r}")


def _build(schema: type[BaseModel], seed: str) -> dict[str, Any]:
    return {
        name: _value(field.annotation, field.metadata, f"{seed}.{name}")
        for name, field in schema.model_fields.items()
        if field.is_required()
    }


def mock_call(
    task: Task, schema: type[BaseModel], messages: list[dict[str, str]]
) -> ProviderResult:
    """A stand-in provider result: the schema instance as JSON, tokens estimated as chars / 4."""
    factory = _factories.get(schema)
    try:
        instance = (
            factory(messages)
            if factory
            else schema.model_validate(_build(schema, f"{task}:{schema.__name__}"))
        )
    except (ValueError, ValidationError) as exc:
        if factory:
            raise
        raise ValueError(
            f"mock mode can't build {schema.__name__} ({exc}); "
            "add a factory with register_mock(schema, factory)"
        ) from exc
    text = instance.model_dump_json()
    input_chars = sum(len(m["content"]) for m in messages)
    return ProviderResult(text, input_chars // 4, len(text) // 4)
