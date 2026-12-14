"""Portable, accessible evidence views with no network or third-party assets."""
import html
import json

from . import __version__


CSS = """
:root{font-family:system-ui,-apple-system,sans-serif;color:#142d42;background:#f5f4ef;line-height:1.6}*{box-sizing:border-box}body{margin:0}main{max-width:1160px;margin:auto;padding:48px 32px}header{border-top:6px solid #175da0;padding:26px 0;border-bottom:1px solid #b9c8ce}h1{font-size:clamp(2rem,5vw,3.7rem);line-height:1.1;letter-spacing:-.04em;margin:12px 0}h2{font-size:1.4rem;margin-top:36px}p{max-width:78ch}.eyebrow{font-family:monospace;text-transform:uppercase;letter-spacing:.14em;color:#175da0}.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:1px;background:#b9c8ce;border:1px solid #b9c8ce;margin:28px 0}.metric{padding:18px;background:#fff}.value{display:block;font-size:1.9rem;font-variant-numeric:tabular-nums;font-weight:650}.label{font-size:.85rem;color:#465d6d}.notice{border-left:4px solid #a46c19;background:#fff5df;padding:14px 20px}.scroll{overflow:auto}.scroll:focus-visible{outline:3px solid #175da0;outline-offset:2px}@media(max-width:700px){.scroll caption span{position:sticky;left:0;display:inline-block}.scroll th:first-child,.scroll td:first-child{position:sticky;left:0;background:#f5f4ef;box-shadow:1px 0 #b9c8ce}}table{width:100%;border-collapse:collapse;background:#fff;font-size:.86rem}caption{text-align:left;font-weight:600;margin:12px 0}th,td{padding:10px 13px;border-bottom:1px solid #d7e0e4;text-align:left;white-space:nowrap;font-variant-numeric:tabular-nums}th{background:#e8eef2;color:#264b65}a{color:#164e87}a:focus-visible,summary:focus-visible,input:focus-visible,select:focus-visible{outline:3px solid #ab5c00;outline-offset:3px}summary{cursor:pointer;padding:13px 0;color:#164e87}pre{background:#112c40;color:#e5eef6;padding:20px;overflow:auto;font-size:.82rem}code{font-family:ui-monospace,monospace}.controls{display:flex;gap:16px;flex-wrap:wrap;margin:20px 0}label{display:grid;gap:4px}input,select{font:inherit;padding:7px;border:1px solid #718696;border-radius:2px;background:white}footer{margin-top:48px;border-top:1px solid #b9c8ce;padding-top:16px;font-size:.85rem;color:#465d6d}@media(max-width:600px){main{padding:24px 16px}th,td{padding:8px}}
.pair{overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
.pair .metric{min-width:0}.pair .value{font-size:clamp(1.4rem,3vw,2rem);line-height:1.25}
.breakdown{max-width:46rem;margin-top:.5rem}
.breakdown div{display:flex;align-items:baseline;justify-content:space-between;gap:12px;border-top:1px solid #b9c8ce;padding:.6rem 0}
.breakdown div:last-child{border-top:2px solid #175da0;font-weight:700;color:#175da0}
.breakdown dd{margin:0;font:600 1.05em ui-monospace,monospace}
.pair caption span{max-width:calc(100vw - 48px)}
.pair th,.pair td{white-space:normal;overflow-wrap:normal}
.pair th:first-child,.pair td:first-child{max-width:10em;overflow-wrap:anywhere}
@media(max-width:600px){.pair .metrics{grid-template-columns:1fr 1fr}.pair .metric{padding:12px}.pair td:first-child,.pair th:first-child{max-width:34vw}.pair table{font-size:.88rem}}
@media print{.pair header,.pair .metrics,.pair tr,.breakdown{break-inside:avoid}.pair .scroll{overflow:visible}.pair th,.pair td{padding:4px;font-size:9pt}.pair details{break-before:auto}main{padding:0}}

"""


def table(rows, columns, caption):
    heads = "".join(f"<th scope=col>{html.escape(label)}</th>" for _, label in columns)
    body = "".join("<tr>" + "".join(f"<td>{html.escape(str(row.get(key, '')))}</td>" for key, _ in columns) + "</tr>" for row in rows)
    return f'<div class="scroll" tabindex="0" role="region" aria-label="{html.escape(caption, quote=True)}"><table><caption><span>{html.escape(caption)}</span></caption><thead><tr>{heads}</tr></thead><tbody>{body}</tbody></table></div>'


def shell(title, body):
    return f'<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width, initial-scale=1"><title>{html.escape(title)}</title><style>{CSS}</style><main>{body}<footer>QueueCraft {html.escape(__version__)} · Local execution research · No order route · Integer accounting</footer></main></html>'


def comparison_report(pair):
    """The static reader uses the same exact integer values as the JSON."""
    a, b, d = pair["a"], pair["b"], pair["delta"]
    intent, ref, align = pair["intent"], pair["reference"], pair["alignment"]

    def signed(n):
        return f"{n:+d}" if n else "0"

    def half(n):
        return ("−" if n < 0 else "") + str(abs(n) // 2) + (".5" if n % 2 else "")

    heading = ("B costs more" if d["cost2"] > 0 else "B costs less" if d["cost2"] < 0
               else "The costs match")
    quantity = intent["quantity"]
    net = d["cost2"]
    change = f'{half(abs(net))} tick × lot units'
    headline = (f'A filled {a["filled"]} lots and B filled {b["filled"]}' if d["filled"]
                else heading + (f' by {change}' if net else ''))
    body = f'''<article class="pair">
<header><div class="eyebrow">QueueCraft / Paired replay</div><h1>{headline}</h1>
<p>{intent["side"].capitalize()} {quantity} lots · {html.escape(pair["policy"])} policy ·
Both native replays and their SQL receipts agree with the saved records.</p></header>
<p>We measure both orders against the same recorded midpoint of
<strong>{half(ref["midpoint2"])} ticks</strong>. Each cost unit below is half a tick × lot.
A positive change means B cost more in this model.</p>'''
    if d["filled"]:
        tie = pair["penalty"]["tie_ticks"]
        above, below = ("B", "A") if d["unfilled"] > 0 else ("A", "B")
        if tie.startswith("-"):
            note = f"{above} costs more for every nonnegative penalty."
        else:
            note = (f"The costs meet at <strong>{tie} ticks per unfinished lot</strong>. "
                    f"{above} costs more above this point." +
                    (f" Below it, {below} costs more." if tie != "0" else ""))
            if "/" in tie:
                note += " The crossing falls between whole-tick settings."
        body += f'''<p class="notice"><strong>Completion differs.</strong> A filled {a["filled"]} of {quantity} lots
and B filled {b["filled"]} of {quantity}. At {intent["penalty_ticks"]} penalty ticks per unfinished lot,
{heading if net else "the costs match"}. {note} This calculation holds fills fixed.
Changing the penalty before replay can change policy decisions.</p>'''
    if d["saved_midpoint2"]:
        body += f'''<p class="notice"><strong>The original references differ.</strong>
The saved costs used the first valid view in each run, at {half(a["saved_midpoint2"])}
and {half(b["saved_midpoint2"])} ticks. Their difference of {signed(d["saved_cost2"])}
becomes {signed(net)} after both use the opening book.</p>'''
    body += '<div class="metrics">' + ''.join(
        f'<div class="metric"><span class="label">{title}</span><span class="value">{value}</span></div>'
        for title, value in (("A · cost", a["cost2"]), ("B · cost", b["cost2"]),
                             ("B − A · cost", signed(net)), ("B − A · filled lots", signed(d["filled"])))
    ) + '</div>'
    changes = pair["changes"]
    body += '<h2>What changed?</h2>'
    columns = [("name", "Setting"), ("a", "A"), ("b", "B")]
    if changes:
        rows = [dict(name=k, a=a["scenario"][k], b=b["scenario"][k]) for k in changes]
        body += table(rows, columns, "Scenario settings · ns in nanoseconds, ppm in parts per million")
        if len(rows) > 1:
            body += '<p>Several settings changed together. This pair cannot isolate the effect of any one setting.</p>'
    else:
        body += '<p>Both runs use identical settings.</p>'
    terms = [("Matched lots at different prices", align["matched_price2"]),
             ("Price of lots filled on one side only", align["one_sided_price2"]),
             ("Fees after rounding per fill", d["fees2"]),
             ("Penalty for unfinished lots", d["penalty2"]), ("Total change", net)]
    body += '<h2>Where the difference comes from</h2><dl class="breakdown">' + ''.join(
        f'<div><dt>{k}</dt><dd>{signed(v)}</dd></div>' for k, v in terms) + '</dl>'
    body += f'''<p>Read each order in fill sequence, with unfinished lots last.
<strong>{align["repriced_lots"]}</strong> lots have a different price and
<strong>{align["changed_completion_lots"]}</strong> filled in only one run.
Lot numbers are positions in the parent order. They do not identify exchange orders.</p>'''

    def describe(fill):
        if not fill:
            return "Unfilled"
        return f'{fill["price"]} ticks · event {fill["event"]} · {fill["arrival_ns"]} ns'

    ranges = align["ranges"]
    if ranges:
        rows = [dict(lots=str(r["first"]) if r["first"] == r["last"] else f'{r["first"]}–{r["last"]}',
                     a=describe(r["a"]), b=describe(r["b"]), cost=signed(r["price_delta2"]))
                for r in ranges[:50]]
        body += table(rows, [("lots", "Lots"), ("a", "A · price, event, arrival"),
                            ("b", "B · price, event, arrival"), ("cost", "Price change in cost units")],
                      "Lots with changed price or completion")
        if len(ranges) > len(rows):
            body += f'<p>Showing the first 50 of {len(ranges)} ranges. The command prints every range in JSON.</p>'
    else:
        body += '<p>No price or completion changes. Arrival times and fill grouping can still differ.</p>'
    body += '<h2>Reconcile the two accounts</h2>'
    fields = (("filled", "Filled lots"), ("unfilled", "Unfinished lots"), ("cash", "Cash in tick × lot"),
              ("saved_midpoint2", "Original midpoint × 2"), ("saved_cost2", "Original cost"),
              ("adjustment2", "Reference adjustment"), ("cost2", "Cost at opening midpoint"))
    rows = [dict(name=label, a=a[k], b=b[k], delta=signed(d[k])) for k, label in fields]
    body += table(rows, [("name", "Measure"), ("a", "A"), ("b", "B"), ("delta", "B − A")],
                  "Cash includes fees. Cost adds the unfinished-lot penalty.")
    body += f'''<p>Each missing lot adds {intent["penalty_ticks"]} ticks.
The opening book uses recorded event {ref["event"]} at {ref["receive_ns"]} ns,
the last update through the parent start at {intent["start_ns"]} ns.
Bid {ref["bid"]} ticks · Ask {ref["ask"]} ticks.</p>
<p class="notice">Hypothetical orders cannot move the recorded market. This comparison measures
sensitivity to assumptions on one recording. It cannot establish live performance.</p>
<details><summary>Recording, order and replay settings</summary>
<p>SHA-256 <code>{pair["input_sha256"]}</code></p>
<p>Recorder end {pair["recording_end_ns"]} ns · DuckDB {html.escape(a["sql"]["version"])}</p>'''
    body += table([dict(name=k, a=v, b=b["scenario"][k]) for k, v in a["scenario"].items()],
                  columns, "All scenario settings")
    body += table([dict(name=k, value=v) for k, v in intent.items()],
                  [("name", "Field"), ("value", "Value")], "Common parent order")
    body += "</details>"
    if pair["input_sha256"] == "c02cc174470b77a7ca93464048469e63e44741d6141b25a9de49dce54421fe25":
        body += '''<p>Normalized 31-second excerpt from PolyOrderbooks (2026),
<a href="https://huggingface.co/datasets/polyorderbooks/polymarket-crypto-5min-l2/tree/2e74c05ab8c0f5cc5379ca934c2abef857ef2a62">Polymarket Crypto 5-Minute Markets</a> ·
<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>.</p>'''
    return shell("QueueCraft | Paired replay", body + "</article>")


def simulation_report(result, sql):
    i, s = result.intent, result.scenario
    metrics = [(f"{result.filled}/{i.quantity}","Lots completed"),(str(result.shortfall2),"Signed cost, twice-money units"),(str(result.fees),"Fees, money units"),(str(result.unfilled),"Unfinished lots")]
    body = '<header><div class=eyebrow>QueueCraft / Execution record</div><h1>Follow every lot.</h1><p>Inspect the decision prefix, hypothetical arrival, fills and account changes for this exact order.</p></header>'
    body += '<div class=metrics>'+''.join(f'<div class=metric><span class=value>{html.escape(v)}</span><span class=label>{html.escape(k)}</span></div>' for v,k in metrics)+'</div>'
    body += f'<p><strong>{html.escape(result.policy)}</strong> · {i.side} · quantity {i.quantity} lots · modeled latency {s.latency_ns} ns · {s.tie}.</p>'
    body += '<p class=notice>Hypothetical fills consume modeled liquidity. Recorded markets never react to this order. Archive capture times are not exchange timestamps; unknown exchange time remains −1. Scenario assumptions are not calibrated guarantees.</p>'
    body += '<h2>Replay or change the order</h2><p>This export includes <a href="input.csv">input.csv</a>, <a href="result.json">result.json</a> and <a href="config.json">config.json</a>. From this export directory, rerun the saved order and independently reconcile its accounting:</p><pre>queuecraft verify .</pre><p>To model a different order, use <code>queuecraft simulate --help</code> and choose a fresh output directory.</p>'
    body += table(result.orders,[("order_id","Order"),("observation_ns","Observed capture ns"),("decision_ns","Decision ns"),("arrival_ns","Arrival ns"),("ack_ns","Acknowledgement ns"),("quantity","Requested lots"),("filled","Filled lots"),("status","Outcome")],"Hypothetical order lifecycle")
    body += table(result.fills,[("order_id","Order"),("event","Recorded event"),("price","Price ticks"),("quantity","Lots"),("notional","Tick × lot"),("fee","Fee"),("exchange_ns","Exchange ns"),("recorded_receive_ns","Capture ns"),("arrival_ns","Arrival ns")],"Modeled fills against recorded depth")
    body += table(result.ledger,[("step","Step"),("time_ns","Arrival ns"),("cash","Cash balance"),("inventory","Inventory lots"),("fees","Cumulative fees"),("filled","Cumulative lots")],"Exact account after every execution")
    body += '<details><summary>Decision prefixes and remaining intent</summary>'+table(result.decisions,[("time_ns","Decision ns"),("event","Observed event"),("quantity","Requested lots"),("remaining","Available intent"),("reserved","In flight"),("fallback","Fallback")],"Policy-visible prefixes")+'</details>'
    body += '<details><summary>Observed book snapshots</summary><p>These levels are recorded state; hypothetical consumption is reflected in subsequent fills, not rewritten into the historical book.</p><pre>'+html.escape("\n".join(result.book_trace))+'</pre></details>'
    body += '<h2>Independent SQL reconciliation</h2><pre>'+html.escape(json.dumps(sql,indent=2))+'</pre>'
    return shell("QueueCraft execution record",body)


def study_report(report):
    counts = {k:sum(s["status"]==k for s in report["stability"]) for k in ("stable","reversal","unresolved")}
    body='<header><div class=eyebrow>QueueCraft / Registered study</div><h1>Where does the ranking hold?</h1><p>Execution-policy comparisons across recorded market windows and declared timing and liquidity assumptions.</p></header>'
    body+='<div class=metrics>'+''.join(f'<div class=metric><span class=value>{v}</span><span class=label>{k}</span></div>' for k,v in [("Executed trials",report["executed"]),("Stable cells",counts["stable"]),("Reversal cells",counts["reversal"]),("Unresolved cells",counts["unresolved"])])+'</div>'
    body+='<p class=notice>Correlated short market windows and imperfect snapshots. The registered UTC-day split and actual day counts limit inference; window bootstrap intervals do not establish independent market-day evidence. A mean sign change may remain unresolved. No profitability or observed queue claim.</p>'
    confirmation=[cell for cell in report["stability"] if cell["split"]=="confirmation"]
    if confirmation:
        unresolved=sum(cell["status"]=="unresolved" for cell in confirmation)
        body+=f'<p><strong>Confirmation: {unresolved} of {len(confirmation)} stratified comparison cells are unresolved.</strong> Cells distinguish policy pair, side, size, deadline and quote/depth group. The metric cards above cover both development and confirmation.</p>'
    if not any(row["condition"]=="ordinary" for row in report["rows"]):
        body+='<p class=notice>The registered initial-spread rule placed every window in one category. There are no ordinary-category windows, so this study cannot compare ordinary and stressed market sessions. The frozen classification is retained.</p>'
    body+='<p>Lower signed cost is better. Cost includes a shared fixed penalty for unfinished lots. Fees are hypothetical constant scenarios, not the venue’s dynamic schedule. <a href="results.json">Full results and registration</a> · <a href="traces.jsonl">Complete executed traces</a></p>'
    body+='<div class=controls><label>Data region<select id=split><option value=confirmation>Confirmation</option><option value=development>Development</option></select></label><label>Search pair, scenario, side or status<input id=filter type=search placeholder="e.g. buy or unresolved"></label></div>'
    rows=[]
    for cell in report["stability"]:
        for scenario in cell["scenarios"]:
            rows.append({**{k:v for k,v in cell.items() if k!="scenarios"},"condition":cell.get("condition","all"),**scenario})
    body+=table(rows,[("split","Region"),("condition","Quote/depth group"),("a","Policy A"),("b","Policy B"),("side","Side"),("size","Lots"),("deadline_s","Deadline s"),("status","Stability"),("scenario","Scenario / compute"),("windows","Windows"),("difference_a_minus_b","A − B cost/lot"),("window_bootstrap95","Window interval")],"Stability map: paired differences in ticks per lot")
    body+='<details><summary>Completion, tail costs, fees and unfinished lots</summary>'+table(report["summary"],[("split","Region"),("policy","Policy"),("scenario","Scenario"),("side","Side"),("size","Lots"),("deadline_s","Deadline s"),("condition","Condition"),("windows","Windows"),("mean_cost","Mean cost"),("p95_cost","95th percentile cost"),("mean_completion","Completion"),("fees","Fees"),("unfilled","Unfinished lots")],"Measured outcomes")+'</details>'
    body+='<details><summary>Retained exclusions</summary><pre>'+html.escape(json.dumps(report["excluded"],indent=2))+'</pre></details>'
    body+='<details><summary>Scope, session days and inference limits</summary><pre>'+html.escape(json.dumps(report.get("limits",[]),indent=2))+'</pre></details>'
    body+='''<script>const split=document.getElementById('split'),filter=document.getElementById('filter');function update(){for(const row of document.querySelector('table').tBodies[0].rows){row.hidden=row.cells[0].textContent!==split.value||!row.textContent.toLowerCase().includes(filter.value.toLowerCase())}}split.addEventListener('change',update);filter.addEventListener('input',update);update()</script>'''
    return shell("QueueCraft stability study",body)
