"""Assertion implementations.

Each function receives the assertion spec + the agent's actual output dict
and returns an AssertionResult. Adding a new assertion type is a single
function + entry in ``ASSERTIONS``.
"""
from __future__ import annotations

import re
from typing import Any

from app.eval.schema import Assertion, AssertionResult


def _walk(obj: Any, path: str) -> Any:
    """Resolve ``a.b.c`` against nested dict/object. Returns _MISSING if absent."""
    if not path:
        return obj
    cur = obj
    for part in path.split("."):
        if cur is None:
            return _MISSING
        if isinstance(cur, dict):
            if part not in cur:
                return _MISSING
            cur = cur[part]
        else:
            cur = getattr(cur, part, _MISSING)
            if cur is _MISSING:
                return _MISSING
    return cur


_MISSING = object()


def _in_set(spec: Assertion, output: Any) -> AssertionResult:
    actual = _walk(output, spec.path)
    allowed = set(spec.expected or ())
    passed = actual in allowed
    return AssertionResult(spec, passed, actual,
                           f"expected one of {sorted(allowed)}" if not passed else "")


def _present(spec: Assertion, output: Any) -> AssertionResult:
    actual = _walk(output, spec.path)
    passed = actual is not _MISSING and actual not in (None, "", [], {})
    return AssertionResult(spec, passed, actual,
                           "missing or empty" if not passed else "")


def _length(spec: Assertion, output: Any) -> AssertionResult:
    actual = _walk(output, spec.path)
    if actual is _MISSING:
        return AssertionResult(spec, False, actual, "path missing")
    try:
        n = len(actual)
    except TypeError:
        return AssertionResult(spec, False, actual, "not sized")
    ops = {
        ">=": n >= spec.expected, ">": n > spec.expected,
        "==": n == spec.expected, "<=": n <= spec.expected, "<": n < spec.expected,
    }
    passed = ops.get(spec.op, False)
    return AssertionResult(spec, passed, n,
                           f"len {n} {spec.op} {spec.expected} failed" if not passed else "")


def _equals(spec: Assertion, output: Any) -> AssertionResult:
    actual = _walk(output, spec.path)
    passed = actual == spec.expected
    return AssertionResult(spec, passed, actual,
                           f"expected {spec.expected!r}" if not passed else "")


def _matches(spec: Assertion, output: Any) -> AssertionResult:
    actual = _walk(output, spec.path)
    if not isinstance(actual, str):
        return AssertionResult(spec, False, actual, "not a string")
    passed = re.search(str(spec.expected), actual) is not None
    return AssertionResult(spec, passed, actual,
                           f"no match for /{spec.expected}/" if not passed else "")


def _predicate(spec: Assertion, output: Any) -> AssertionResult:
    if spec.predicate is None:
        return AssertionResult(spec, False, None, "no predicate set")
    try:
        passed = bool(spec.predicate(output))
    except Exception as e:
        return AssertionResult(spec, False, None, f"predicate raised: {e}")
    return AssertionResult(spec, passed, None, "" if passed else "predicate False")


ASSERTIONS = {
    "in_set": _in_set,
    "present": _present,
    "length": _length,
    "equals": _equals,
    "matches": _matches,
    "predicate": _predicate,
}


def evaluate(spec: Assertion, output: Any) -> AssertionResult:
    fn = ASSERTIONS.get(spec.kind)
    if fn is None:
        return AssertionResult(spec, False, None, f"unknown assertion kind '{spec.kind}'")
    return fn(spec, output)
