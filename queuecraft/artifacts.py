"""Strict local readers shared by verification and paired replay."""

import hashlib
import json
from dataclasses import fields
from pathlib import Path

from .policies import POLICIES
from .reconcile import reconcile
from .sdk import Intent, Scenario, events_from_csv, integer, run


def read_input(path):
    path = Path(path)
    maximum = 64 * 1024**2
    with path.open("rb") as source:
        data = source.read(maximum + 1)
    if len(data) > maximum:
        raise ValueError("input exceeds 64 MiB")
    return data.decode("ascii")


def read_json(path):
    def object_members(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON object member")
            result[key] = value
        return result

    def nonfinite(value):
        raise ValueError("non-finite JSON number")

    document = json.loads(
        Path(path).read_text(), object_pairs_hook=object_members, parse_constant=nonfinite
    )
    if not isinstance(document, dict):
        raise TypeError(f"{Path(path).name} must contain a JSON object")
    return document


def _keys(expected, saved, where):
    missing, extra = expected - saved, saved - expected
    if missing:
        raise ValueError(f"{where} missing field {min(missing)}")
    if extra:
        raise ValueError(f"{where} unexpected field {min(extra)}")


def _check_json(expected, saved, where):
    """Report the first differing path, including types and sequence positions."""
    if type(expected) is not type(saved):
        raise ValueError(f"{where} has a different type")
    if isinstance(expected, dict):
        _keys(expected.keys(), saved.keys(), where)
        for key, value in expected.items():
            _check_json(value, saved[key], f"{where}.{key}")
    elif isinstance(expected, list):
        if len(expected) != len(saved):
            raise ValueError(f"{where} has a different length")
        for i, (a, b) in enumerate(zip(expected, saved, strict=True)):
            _check_json(a, b, f"{where}[{i}]")
    elif expected != saved:
        raise ValueError(f"{where} differs")


def _receipt(path, actual, message):
    try:
        _check_json(actual, read_json(path), path.name)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{message} – {exc}") from exc


def batch(events, intent, policy, scenario, end):
    """Only complete, SQL-representable recordings can be batch exports."""
    integer(end, "recording_end_ns")
    if end < intent.deadline_ns:
        raise ValueError("declared recording coverage ends before requested deadline")
    result = run(events, intent, POLICIES[policy](), scenario, recording_end_ns=end, trace_books=True)
    integer(result.benchmark2, "benchmark2", 1)
    return result


def accounting(result):
    try:
        sql = reconcile(result)
    except ImportError as exc:
        raise ValueError("install queuecraft with the study extra to verify SQL receipts") from exc
    if sql["violations"]:
        raise ValueError(sql)
    return sql


def _settings(kind, data):
    name = f"config.json.{kind.__name__.lower()}"
    if not isinstance(data, dict):
        raise TypeError(f"{name} must be a JSON object")
    _keys({field.name for field in fields(kind)}, data.keys(), name)
    try:
        return kind(**data)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"{name} – {exc}") from exc


def replay_export(root):
    """Recreate a complete v2 export without executing any stored code."""
    config = read_json(root / "config.json")
    if "schema_version" not in config:
        raise ValueError("config.json missing field schema_version")
    if type(config["schema_version"]) is not int or config["schema_version"] != 2:
        raise ValueError(
            "config.json schema_version requires its recorded source version. Use a schema 2 export"
        )
    _keys(
        {"schema_version", "policy", "intent", "scenario", "input_sha256", "recording_end_ns"},
        config.keys(),
        "config.json",
    )
    intent = _settings(Intent, config["intent"])
    scenario = _settings(Scenario, config["scenario"])
    policy = config["policy"]
    if not isinstance(policy, str) or policy not in POLICIES:
        raise ValueError("unknown policy in config.json")
    data = read_input(root / "input.csv")
    digest = hashlib.sha256(data.encode("ascii")).hexdigest()
    if digest != config["input_sha256"]:
        raise ValueError("input hash differs from export (config.json.input_sha256)")
    events = events_from_csv(data)
    result = batch(events, intent, policy, scenario, config["recording_end_ns"])
    _receipt(root / "result.json", result.as_dict(), "fresh replay differs from saved trace")
    sql = accounting(result)
    _receipt(root / "sql.json", sql, "fresh SQL accounting differs from saved receipt")
    start = max((e.index for e in events if e.receive_ns <= intent.start_ns), default=None)
    return result, digest, start, sql
