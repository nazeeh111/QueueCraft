# Check two fills against one reference

A single recording can give two orders different starting prices even when their instructions match. A policy that sees its first usable book later can start measuring cost later, too. The paired reader holds the reference still and shows both calculations.

## Reproduce the seven-lot case

Use the [current source installation](../README.md#current-source-first-run) with the `study` extra. From the checkout root, choose a new file outside the two export folders.

```sh
queuecraft compare docs/presentation/latency-0 docs/presentation/latency-55 --html pair.html
```

Open **pair.html** locally. The command also prints JSON. It runs no external services. Both folders contain [synthetic evidence](presentation/README.md). The saved reports and ZIP predate this command.

| Measure | A · 0 ms | B · 55 ms | B − A |
| --- | ---: | ---: | ---: |
| Cash after fees in tick × lot | 695 | 693 | −2 |
| Lots completed | 7 | 7 | 0 |
| Price cost in half units | 20 | 24 | +4 |
| Fees in half units | 4 | 4 | 0 |
| Total cost in half units | 24 | 28 | +4 |

The third and fourth sell lots lost one tick each when a depth update preceded the second arrival. That is the entire difference. The model rounds fees up once per fill. Splitting the two fees between individual lots would suggest precision the record does not contain.

## Reproduce a misleading tie

The [second synthetic recording](../examples/moving-view.csv) changes both quotes after 50 ms. Both parents start at zero with a one-second decision interval. B's one-millisecond observation delay leaves it without a book at the first decision, so it first acts at one second.

```sh
for delay in 0 1; do
  queuecraft simulate examples/moving-view.csv --side buy --size 7 \
    --observation-ms "$delay" --recording-end-ns 7000000000 --deadline 3 \
    --out "view-$delay"
done
queuecraft compare view-0 view-1 --html moving.html
```

| Seven-lot buy | A | B |
| --- | ---: | ---: |
| Saved midpoint in ticks | 101 | 104 |
| Fill price in ticks | 102 | 105 |
| Cost at the saved midpoint in half units | 14 | 14 |
| Adjustment in half units | 0 | 42 |
| Cost at 101 ticks in half units | 14 | 56 |

The saved numbers answer different questions. The new comparison fixes the opening midpoint before looking at either cost. It changes no fill, registered study, policy or export.

## When fewer fills cost less

The [31-second recorded excerpt](DATA.md) comes from PolyOrderbooks (2026), *Polymarket Crypto 5-Minute Markets: 1-Second L2 Order Books*, CC BY 4.0. The recording uses the repository's normalized window and declared recorder bounds. Only the orders are simulated.

```sh
for ms in 0 55; do
  queuecraft simulate examples/recorded.csv --size 25 --policy twap \
    --recording-metadata examples/recorded-provenance.json --latency-ms "$ms" \
    --out "tape-$ms"
done
queuecraft compare tape-0 tape-55 --html tape.html
```

Under the default ten-tick penalty, A fills 25 lots for 1,210 half units. B fills 10 for 400. The first ten have identical prices. Moving lots 11–25 from filled to unfinished removes 1,110 half units of price cost while adding 300 half units of penalty.

For these fixed fills, the difference B − A at penalty `p` is `−1110 + 30p`. At 36 ticks it is −30, at **37** it is zero and at 38 it is +30. An unfinished order can look cheaper solely because of this scoring choice.

The JSON `penalty` object gives the intercept and slope in half units. `tie_ticks` is an exact rational string for its crossing, possibly negative. A fraction identifies a crossing between accepted whole-tick penalties. If completion is equal, the slope is zero and there is no unique crossing. A new simulation at a different penalty may make different decisions, especially for horizon policies.

## Reading the JSON

* A and B must have the same input bytes, parent intent, policy and recorder end. Every scenario field appears in each run. `changes` lists the fields with different values. Several changes together cannot identify an individual effect.
* The reference is the last synchronized, two-sided recorded state through the parent start, including every event tied at that timestamp. If that **final** state is missing, one-sided or in a gap, comparison stops. There is no search backward or forward for another quote. This recorded reference is independent of either policy's available information.
* Prices and midpoint are in ticks. A money unit is one tick × lot. The suffix `2` means the value is doubled, so half-tick midpoints stay exact. Cash includes fees. For opening bid plus ask `m`, the cost is `-2 × cash - inventory × m + 2 × unfinished × penalty_ticks`. It must equal the saved cost plus `inventory × (saved_midpoint2 - m)`.
* `alignment.ranges` lists only changes in price or completion, ordered by cumulative filled quantity. An unfinished suffix has no fill. Ranges use inclusive parent positions starting at one. Equal prices at different times need no price attribution. Consult the verified results for the full order chronology. Time and space for alignment scale with fill count. The HTML lists the first 50 differences and the JSON retains all of them.
* Sum `matched_price2`, `one_sided_price2`, `delta.fees2` and `delta.penalty2` to get `delta.cost2`. The first two fields are inside `alignment`. Positive means B costs more under these assumptions. Reverse the arguments to reverse all signed differences.

## When the pair is refused

Run `queuecraft verify` on the named directory. Recover the original complete input, configuration, result and SQL receipt together. Schema 2 requires all fields, even a delay equal to its default. The declared recorder end must reach the parent deadline. A lower-level SDK run can model earlier expiry, but a truncated recording cannot serve as a complete batch comparison. The saved midpoint sum must fit the signed 64-bit SQL field `benchmark2`. A legacy export needs its recorded source version. If the original is unavailable, create a new simulation in a new directory and label the change. The command never repairs evidence by guessing a setting.

A successful replay establishes consistency with the current implementation. It cannot authenticate who generated the files. Both runs are hypothetical. Recorded liquidity does not respond to the order. Missing completion carries an explicit fixed penalty. The result cannot estimate opportunity cost in an actual market or rank policies in general.

## Why these boundaries

The [CFA Institute execution reading](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/trade-strategy-execution) separates reference choice and costs. [Perold's implementation shortfall](https://www.degruyterbrill.com/document/doi/10.1515/9781400829408-014/html) motivates comparing a decision with a common reference. QueueCraft uses its own [fixed penalty and accounting contract](CONTRACT.md).

[HftBacktest distinguishes the latency clocks](https://hftbacktest.readthedocs.io/en/latest/latency_models.html) and [documents fill assumptions](https://hftbacktest.readthedocs.io/en/latest/order_fill.html). [NautilusTrader documents its historical simulation model](https://nautilustrader.io/docs/latest/concepts/backtesting/). These are reasons to preserve the underlying recording, distinguish observation from arrival, and show changed assumptions explicitly. The examples make no empirical comparison to those engines.
