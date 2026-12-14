"""Strict local readers shared by verification and paired replay."""
from dataclasses import fields
import hashlib
import json
from pathlib import Path

from .policies import POLICIES
from .reconcile import reconcile
from .sdk import Intent, Scenario, events_from_csv, integer, run


def read_input(path):
    path=Path(path)
    maximum=64*1024**2
    with path.open("rb") as source:
        data=source.read(maximum+1)
    if len(data)>maximum:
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

    document = json.loads(Path(path).read_text(), object_pairs_hook=object_members, parse_constant=nonfinite)
    if not isinstance(document, dict):
        raise ValueError("expected a JSON object")
    return document


def _same_json(expected, saved):
    """Compare a saved JSON tree without equating booleans and integer fields."""
    if type(expected) is not type(saved):
        return False
    if isinstance(expected, dict):
        return expected.keys() == saved.keys() and all(
            _same_json(value, saved[key]) for key, value in expected.items()
        )
    if isinstance(expected, list):
        return len(expected) == len(saved) and all(
            _same_json(a, b) for a, b in zip(expected, saved)
        )
    return expected == saved


def _settings(kind, data):
    """Require every field the v2 exporter writes, even one equal to a default."""
    if not isinstance(data, dict):
        raise ValueError(f"{kind.__name__} must be a JSON object")
    names = {field.name for field in fields(kind)}
    missing, extra = names - data.keys(), data.keys() - names
    if missing:
        raise ValueError(f"missing {kind.__name__} field {min(missing)}")
    if extra:
        raise ValueError(f"unexpected {kind.__name__} field {min(extra)}")
    try:
        return kind(**data)
    except TypeError as exc:
        raise ValueError(f"invalid {kind.__name__} field type") from exc


def replay_export(root):
    """Recreate a complete v2 export without executing any stored code."""
    config = read_json(root / "config.json")
    if type(config.get("schema_version")) is not int or config["schema_version"] != 2:
        raise ValueError("legacy export requires its recorded source version; schema 2 declares recording_end_ns")
    unknown = config.keys() - {"schema_version", "policy", "intent", "scenario", "input_sha256", "recording_end_ns"}
    if unknown:
        raise ValueError(f"unexpected config.json field {min(unknown)}")
    intent = _settings(Intent, config.get("intent"))
    scenario = _settings(Scenario, config.get("scenario"))
    policy = config.get("policy")
    if not isinstance(policy, str) or policy not in POLICIES:
        raise ValueError("unknown policy in config.json")
    end = integer(config.get("recording_end_ns"), "recording_end_ns")
    data = read_input(root / "input.csv")
    digest = hashlib.sha256(data.encode("ascii")).hexdigest()
    if digest != config.get("input_sha256"):
        raise ValueError("input hash differs from export")
    events = events_from_csv(data)
    result = run(events, intent, POLICIES[policy](), scenario, recording_end_ns=end, trace_books=True)
    if not _same_json(result.as_dict(), read_json(root / "result.json")):
        raise ValueError("fresh replay differs from saved trace")
    try:
        sql = reconcile(result)
    except ImportError as exc:
        raise ValueError("install queuecraft with the study extra to verify SQL receipts") from exc
    if sql["violations"]:
        raise ValueError(sql)
    if not _same_json(sql, read_json(root / "sql.json")):
        raise ValueError("fresh SQL accounting differs from saved receipt")
    start = max((e.index for e in events if e.receive_ns <= intent.start_ns), default=None)
    return result, digest, start, sql
