"""The saved seven-lot case, a moving reference and independent hand arithmetic."""

import json
import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from queuecraft import Intent, Scenario, Simulation
from queuecraft.cli import main
from queuecraft.compare import _align, compare

ROOT = Path(__file__).resolve().parents[1]
PAIRS = ROOT / "docs/presentation"
A, B = PAIRS / "latency-0", PAIRS / "latency-55"
HEADER = "event,exchange_ns,receive_ns,kind,side,price,quantity\n"
TWO = "0,-1,0,S,B,100,10000\n0,-1,0,S,A,102,10000\n"
SHIFT = "1,-1,50000000,S,B,103,10000\n1,-1,50000000,S,A,105,10000\n"


def simulate(tmp, name, rows=TWO + SHIFT, *flags):
    file, dest = tmp / "tape.csv", tmp / name
    file.write_text(HEADER + rows)
    assert (
        main(
            [
                "simulate",
                str(file),
                "--size",
                "7",
                "--deadline",
                "3",
                "--recording-end-ns",
                "7000000000",
                "--out",
                str(dest),
                *flags,
            ]
        )
        == 0
    )
    return dest


def refuses(capsys, message, *args):
    capsys.readouterr()
    with pytest.raises(SystemExit) as error:
        main([str(s) for s in args])
    assert error.value.code == 2
    out, err = capsys.readouterr()
    assert not out and message in err and "Traceback" not in err


def test_shipped_pair_and_read_only_outputs(tmp_path, capsys):
    def inputs():
        return {p: p.read_bytes() for d in (A, B) for p in d.iterdir()}

    before = inputs()
    page = tmp_path / "one.html"
    assert main(["compare", str(A), str(B), "--html", str(page)]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["changes"] == ["latency_ns"]
    assert [data[k]["cost2"] for k in ("a", "b", "delta")] == [24, 28, 4]
    assert data["alignment"]["ranges"] == [
        {
            "first": 3,
            "last": 4,
            "price_delta2": 4,
            "a": {"event": 0, "price": 100, "arrival_ns": 0},
            "b": {"event": 1, "price": 99, "arrival_ns": 55_000_000},
        }
    ]
    html = page.read_text()
    assert "3–4" in html and "100 ticks · event 0" in html and "B costs more by 2" in html
    assert "<script" not in html and "https:" not in html and str(A) not in html
    refuses(capsys, "File exists", "compare", B, A, "--html", page)
    refuses(capsys, "outside both", "compare", A, B, "--html", B / "new.html")
    assert page.read_text() == html and inputs() == before
    reverse = compare(B, A)
    assert reverse["delta"] == {k: -v for k, v in data["delta"].items()}
    equal = compare(A, A)
    assert not equal["changes"] and not any(equal["delta"].values()) and not equal["alignment"]["ranges"]


def test_delayed_view_tie_uses_the_common_midpoint(tmp_path, capsys):
    a = simulate(tmp_path, "now")
    b = simulate(tmp_path, "later", TWO + SHIFT, "--observation-ms", "1")
    page = tmp_path / "moving.html"
    capsys.readouterr()
    main(["compare", str(a), str(b), "--html", str(page)])
    data = json.loads(capsys.readouterr().out)
    assert data["a"]["saved_cost2"] == data["b"]["saved_cost2"] == 14
    assert (data["a"]["saved_midpoint2"], data["b"]["saved_midpoint2"]) == (202, 208)
    assert (data["a"]["cost2"], data["b"]["cost2"]) == (14, 56)
    assert data["delta"]["cost2"] == data["alignment"]["matched_price2"] == 42
    assert "original references differ" in page.read_text()


@pytest.mark.parametrize("side", ["buy", "sell"])
def test_partial_empty_and_odd_ticks(tmp_path, side):
    # One decision. The full case fills 7 and pays a single ceiling fee.
    # 300 ppm of 10000 visible lots supplies three. A gap of half a tick
    # contributes exactly one twice-money unit per filled lot on either side.
    rows = TWO.replace("102", "101")
    flags = ("--side", side, "--deadline", "0")
    a = simulate(tmp_path, "full", rows, *flags, "--fee-ppm", "1")
    b = simulate(tmp_path, "part", rows, *flags, "--liquidity-ppm", "300")
    c = simulate(tmp_path, "none", rows, *flags, "--liquidity-ppm", "0")
    p = compare(a, b)
    assert p["reference"]["midpoint2"] == 201
    assert p["penalty"]["tie_ticks"] == "3/4"
    assert set(p["changes"]) == {"fee_ppm", "liquidity_ppm"}
    assert (p["a"]["cost2"], p["b"]["cost2"]) == (9, 83)
    assert (p["alignment"]["one_sided_price2"], p["delta"]["fees2"], p["delta"]["penalty2"]) == (-4, -2, 80)
    assert p["alignment"]["ranges"][0]["b"] is None
    assert p["alignment"]["changed_completion_lots"] == 4
    assert compare(b, a)["alignment"]["one_sided_price2"] == 4
    assert compare(c, c)["a"]["cost2"] == 140
    assert compare(c, a)["delta"]["cost2"] == -131


def test_last_start_tie_and_no_lookahead_across_gap(tmp_path):
    tied = TWO + SHIFT.replace("50000000", "0")
    nosync = TWO + "1,-1,0,G,B,1,0\n" + SHIFT.replace("1,-1", "2,-1")
    same = simulate(tmp_path, "tied", tied)
    assert compare(same, same)["reference"] == {
        "event": 1,
        "receive_ns": 0,
        "bid": 103,
        "ask": 105,
        "midpoint2": 208,
    }
    recovered = simulate(tmp_path, "later", nosync)
    with pytest.raises(ValueError, match="export A.*synchronized"):
        compare(recovered, recovered)


def test_size_is_bounded_by_fills():
    qty = 10_000_000
    run = Simulation(
        Intent("buy", qty, 0, 1),
        Scenario(),
        "Immediate",
        1,
        fills=[{"quantity": qty, "price": 100, "event": 0, "arrival_ns": 0}],
        filled=qty,
    )
    other = replace(run, fills=[], filled=0, unfilled=qty)
    change = _align(run, other, 199)
    assert len(change["ranges"]) == 1 and change["one_sided_price2"] == -qty


@pytest.mark.parametrize(
    "field, option, value",
    [
        ("intent", "--size", "8"),
        ("policy", "--policy", "twap"),
        ("recording_end_ns", "--recording-end-ns", "8000000000"),
        ("input recordings", "--side", "buy"),
    ],
)
def test_pair_contract(tmp_path, field, option, value):
    a = simulate(tmp_path, "a")
    b = simulate(tmp_path, "b", TWO if field == "input recordings" else TWO + SHIFT, option, value)
    with pytest.raises(ValueError, match=f"different {field}"):
        compare(a, b)


@pytest.mark.parametrize(
    "field",
    [
        "ack_delay_ns",
        "side",
        "policy",
        "intent",
        "unlisted",
        "new_flag",
        "recording_end_ns",
        "input_sha256",
        "sql",
        "result",
    ],
)
def test_bad_second_export_never_writes_a_report(tmp_path, capsys, field):
    copy = tmp_path / "b"
    shutil.copytree(B, copy)
    cfg = copy / "config.json"
    settings = json.loads(cfg.read_bytes())
    if field == "ack_delay_ns":
        del settings["scenario"][field]
    elif field == "side":
        settings["intent"][field] = []
    elif field == "new_flag":
        settings["scenario"][field] = 0
    elif field == "unlisted":
        settings[field] = 1
    elif field in ("result", "sql"):
        (copy / f"{field}.json").write_text("{}")
    else:
        settings[field] = [] if field == "policy" else None
    cfg.write_text(json.dumps(settings))
    page = tmp_path / "comparison.html"
    refuses(capsys, "export B", "compare", A, copy, "--html", page)
    if field in ("ack_delay_ns", "unlisted", "new_flag"):
        refuses(capsys, field, "verify", copy)
    assert not page.exists()


def test_real_recording_separates_completion_from_cost(tmp_path):
    from queuecraft.report import comparison_report

    runs = {}
    for penalty in (10, 36, 37, 38):
        for ms in (0, 55):
            path = tmp_path / f"{penalty}-{ms}"
            main(
                [
                    "simulate",
                    str(ROOT / "examples/recorded.csv"),
                    "--size",
                    "25",
                    "--policy",
                    "twap",
                    "--recording-metadata",
                    str(ROOT / "examples/recorded-provenance.json"),
                    "--latency-ms",
                    str(ms),
                    "--penalty-ticks",
                    str(penalty),
                    "--out",
                    str(path),
                ]
            )
            runs[penalty, ms] = path
        pair = compare(runs[penalty, 0], runs[penalty, 55])
        assert (pair["a"]["filled"], pair["b"]["filled"]) == (25, 10)
        assert pair["penalty"] == {"fixed_fills_intercept2": -1110, "per_tick2": 30, "tie_ticks": "37"}
        assert pair["delta"]["cost2"] == -1110 + 30 * penalty
        assert pair["alignment"]["matched_price2"] == 0
    page = comparison_report(pair)
    assert "37 ticks per unfinished lot" in page and "Completion differs" in page
    assert "PolyOrderbooks" in page
    reverse = compare(runs[10, 55], runs[10, 0])
    assert reverse["penalty"]["tie_ticks"] == "37"
    assert "A costs more above" in comparison_report(reverse)


def test_deadline_is_inclusive_and_coverage_cannot_be_silently_shortened(tmp_path, capsys):
    full = simulate(tmp_path, "full", TWO, "--deadline", "1", "--recording-end-ns", "1000000000")
    assert compare(full, full)["delta"]["cost2"] == 0
    short = tmp_path / "short"
    shutil.copytree(full, short)
    for file in ("config.json", "result.json"):
        p = short / file
        doc = json.loads(p.read_text())
        doc["recording_end_ns"] = 50_000_000
        p.write_text(json.dumps(doc))
    refuses(capsys, "coverage", "verify", short)
    for a, b, side in ((full, short, "B"), (short, full, "A")):
        page = tmp_path / "no.html"
        refuses(
            capsys,
            f"export {side} failed verification – declared recording coverage",
            "compare",
            a,
            b,
            "--html",
            page,
        )
        assert not page.exists()


@pytest.mark.parametrize(
    "name,attr",
    [
        ("config", "schema_version"),
        ("config", "input_sha256"),
        ("config", "policy"),
        ("sql", "version"),
        ("result", "quantity"),
        ("result", "surprise"),
    ],
)
def test_missing_and_extra_fields_identify_the_first_path(tmp_path, capsys, name, attr):
    altered = tmp_path / "changed"
    shutil.copytree(A, altered)
    path = altered / (name + ".json")
    doc = json.loads(path.read_text())
    parent = doc["fills"][0] if attr == "quantity" else doc
    if attr == "surprise":
        parent[attr] = "extra"
    else:
        del parent[attr]
    path.write_text(json.dumps(doc))
    key = name + ".json" + (".fills[0]" if attr == "quantity" else "")
    kind = "unexpected" if attr == "surprise" else "missing"
    refuses(capsys, f"{key} {kind} field {attr}", "verify", altered)


def test_sql_signed_midpoint_limit_is_checked_before_publication(tmp_path, capsys):
    for bid in (2**62 - 1, 2**62):
        tape = tmp_path / "large.csv"
        tape.write_text(HEADER + f"0,-1,0,S,B,{bid},10000\n0,-1,0,S,A,{bid + 1},10000\n")
        dest = tmp_path / str(bid)
        args = [
            "simulate",
            str(tape),
            "--deadline",
            "0",
            "--recording-end-ns",
            "0",
            "--size",
            "1",
            "--out",
            str(dest),
        ]
        if bid == 2**62 - 1:
            assert main(args) == 0
            assert compare(dest, dest)["a"]["saved_midpoint2"] == 2**63 - 1
        else:
            refuses(capsys, "benchmark2", *args)
            assert not dest.exists()
