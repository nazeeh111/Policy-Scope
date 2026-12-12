"""JSON and evidence primitives adapted from nstack. See NOTICE.md."""

from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while block := handle.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _validate(value: Any) -> None:
    # JSON coercions such as {1: ...} -> {"1": ...} can alias different calls.
    if type(value) is dict:
        for key, child in value.items():
            if type(key) is not str:
                raise TypeError("JSON object keys must be strings")
            _validate(child)
    elif type(value) is list:
        for child in value:
            _validate(child)
    elif type(value) is float:
        if not math.isfinite(value):
            raise ValueError("non-finite JSON number")
    elif type(value) not in (str, int, bool, type(None)):
        raise TypeError("use only JSON values, including lists for arrays")


def loads(raw: str | bytes) -> Any:
    result = json.loads(raw, object_pairs_hook=_unique)
    _validate(result)
    return result


def canonical(value: Any) -> str:
    _validate(value)
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    )


def sha(value: str | bytes) -> str:
    return hashlib.sha256(value.encode("utf-8") if isinstance(value, str) else value).hexdigest()


def fingerprint(value: Any) -> str:
    return sha(canonical(value))


def pointer(value: Any, path: str) -> Any:
    """Resolve an RFC 6901 pointer. Distinguish absent keys, nulls, and scalars."""
    if path == "":
        return value
    if not path.startswith("/"):
        raise ValueError("JSON Pointer must be empty or begin with /")
    for token in path[1:].split("/"):
        if re.search(r"~(?![01])", token):
            raise ValueError("invalid JSON Pointer escape")
        token = token.replace("~1", "/").replace("~0", "~")
        if isinstance(value, list):
            if not re.fullmatch(r"0|[1-9][0-9]*", token):
                raise ValueError("invalid array index")
            value = value[int(token)]
        elif isinstance(value, dict):
            value = value[token]
        else:
            raise ValueError("JSON Pointer traverses a scalar")
    return value
