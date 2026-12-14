"""Paired sensitivity analysis of two independently replayed local exports."""

from dataclasses import asdict
from fractions import Fraction
from pathlib import Path

from . import __version__
from .artifacts import replay_export
from .sdk import Simulation, _levels


def _load(label: str, root: Path):
    try:
        result, digest, start, sql = replay_export(root)
        if start is None:
            raise ValueError("no recorded book at the start of the order")
        event, _, received, valid, bids, asks = _levels(result.book_trace[start])
        if not valid or not bids or not asks:
            raise ValueError("the starting book must be synchronized and two-sided")
        reference = {
            "event": event,
            "receive_ns": received,
            "bid": bids[0][0],
            "ask": asks[0][0],
            "midpoint2": bids[0][0] + asks[0][0],
        }
        # The SQL and trace checks have completed. Retain only what the pair uses.
        result.book_trace.clear()
        result.decisions.clear()
        result.orders.clear()
        result.ledger.clear()
        return result, digest, reference, sql
    except (TypeError, ValueError, OSError, OverflowError) as exc:
        raise ValueError(f"export {label} failed verification – {exc}") from exc


def _totals(run: Simulation, mid2: int) -> dict:
    sign = 1 if run.intent.side == "buy" else -1
    price2 = sum(sign * f["quantity"] * (2 * f["price"] - mid2) for f in run.fills)
    penalty2 = 2 * run.unfilled * run.intent.penalty_ticks
    cost2 = price2 + 2 * run.fees + penalty2
    adjustment2 = run.inventory * (run.benchmark2 - mid2)
    if cost2 != -2 * run.cash - run.inventory * mid2 + penalty2 or cost2 != run.shortfall2 + adjustment2:
        raise ValueError("fill, cash and original cost calculations disagree")
    return {
        "filled": run.filled,
        "unfilled": run.unfilled,
        "cash": run.cash,
        "inventory": run.inventory,
        "saved_midpoint2": run.benchmark2,
        "saved_cost2": run.shortfall2,
        "adjustment2": adjustment2,
        "price2": price2,
        "fees2": 2 * run.fees,
        "penalty2": penalty2,
        "cost2": cost2,
    }


def _spans(run: Simulation):
    """Cumulative ends let a single fill cover millions of parent lots."""
    end = 0
    for fill in run.fills:
        end += fill["quantity"]
        yield end, {k: fill[k] for k in ("price", "event", "arrival_ns")}
    if run.unfilled:
        yield end + run.unfilled, None


def _align(a: Simulation, b: Simulation, mid2: int) -> dict:
    sign = 1 if a.intent.side == "buy" else -1
    left, right = _spans(a), _spans(b)
    stop_a = stop_b = previous = 0
    changed = []
    repriced = switched = matched2 = one_sided2 = 0
    while previous < a.intent.quantity:
        if previous == stop_a:
            stop_a, x = next(left)
        if previous == stop_b:
            stop_b, y = next(right)
        stop = min(stop_a, stop_b)
        count = stop - previous
        if x and y:
            amount = 2 * sign * count * (y["price"] - x["price"])
            matched2 += amount
            if amount:
                repriced += count
        elif x or y:
            amount = sign * count * (2 * (y or x)["price"] - mid2) * (1 if y else -1)
            one_sided2 += amount
            switched += count
        else:
            break
        if amount or x is None or y is None:
            changed.append({"first": previous + 1, "last": stop, "a": x, "b": y, "price_delta2": amount})
        previous = stop
    return {
        "matched_price2": matched2,
        "one_sided_price2": one_sided2,
        "repriced_lots": repriced,
        "changed_completion_lots": switched,
        "ranges": changed,
    }


def _penalty(delta: dict) -> dict:
    """Revalue only the recorded fills. A new policy run could change them."""
    slope = 2 * delta["unfilled"]
    constant = delta["price2"] + delta["fees2"]
    crossing = Fraction(-constant, slope) if slope else None
    return {
        "fixed_fills_intercept2": constant,
        "per_tick2": slope,
        "tie_ticks": str(crossing) if crossing is not None else None,
    }


def compare(a: Path, b: Path) -> dict:
    """Return B minus A at the last recorded midpoint through parent start."""
    left, digest, reference, sql_a = _load("A", a)
    right, other, check, sql_b = _load("B", b)
    if digest != other:
        raise ValueError("different input recordings")
    for field in ("intent", "policy", "recording_end_ns"):
        if getattr(left, field) != getattr(right, field):
            raise ValueError(f"different {field} across exports")
    if reference != check:
        raise ValueError("different starting books")
    mid2 = reference["midpoint2"]
    x, y = _totals(left, mid2), _totals(right, mid2)
    delta = {k: y[k] - x[k] for k in x}
    alignment = _align(left, right, mid2)
    if delta["price2"] != alignment["matched_price2"] + alignment["one_sided_price2"]:
        raise ValueError("price attribution disagrees with fill totals")
    sa, sb = asdict(left.scenario), asdict(right.scenario)
    return {
        "schema": "queuecraft.comparison.v1",
        "version": __version__,
        "input_sha256": digest,
        "policy": left.policy,
        "recording_end_ns": left.recording_end_ns,
        "intent": asdict(left.intent),
        "reference": reference,
        "changes": [k for k in sa if sa[k] != sb[k]],
        "a": {**x, "scenario": sa, "sql": sql_a},
        "b": {**y, "scenario": sb, "sql": sql_b},
        "delta": delta,
        "alignment": alignment,
        "penalty": _penalty(delta),
    }
