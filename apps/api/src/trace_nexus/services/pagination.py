"""Opaque keyset cursors: base64url JSON of the last item's sort key."""

import base64
import binascii
import json
from datetime import datetime
from uuid import UUID

from trace_nexus.api.errors import InvalidInputError


def encode_cursor(time: datetime, id_: UUID) -> str:
    raw = json.dumps([time.isoformat(), str(id_)]).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, UUID]:
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4))
        time, id_ = json.loads(raw)
        return datetime.fromisoformat(time), UUID(id_)
    except (binascii.Error, ValueError, TypeError) as exc:
        raise InvalidInputError("query.cursor: Invalid cursor") from exc
