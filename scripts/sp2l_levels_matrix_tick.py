"""SP2L XAUUSD: runner signals that sit on a level, with a small set of exits.

READ-ONLY towards MT5. Needs the tick cache from sp2l_exit_matrix_tick.py.

Idea taken from the source video: "do not do it everywhere, use levels".
Levels (fixed before any result was seen, no tuned distances):
  round25   : a multiple of 25 USD
  prevday   : high or low of the previous trading day (chart clock)
  prevweek  : high or low of the previous week
  anylevel  : any of the three
A signal "sits on" a level when the level lies inside its risk zone, between the
stop and the entry. Everything else is the unchanged runner (same signals,
fills, one position at a time).

Walk-forward: results are split at --split (default 2026-11-01). A combination
passes only if it is positive before AND after the split, positive in USD, and
the 95% interval of its average R is above zero over the whole period, with at
least 100 trades (on random prices, filters with fewer trades often looked profitable). The
unfiltered runner with the same exit is printed next to it, so you can see
whether the level filter or the exit made the difference.
Money management: the last column is the worst drawdown when every trade risks
1% of the account and profits compound. It says nothing about edge.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

import sp2l_exit_matrix_tick as x
from sp2l_exit_matrix_tick import Exit, MIN_MS

HERE = Path(__file__).resolve().parent
DAY_MS = 86_400_000

EXITS = [
    x.VARIANTS[0],                       # current runner exit
    Exit("tp1R", 1), Exit("tp2R", 2),
    Exit("fixed tp4R", 4), Exit("fixed tp6R", 6), Exit("fixed tp8R", 8),
    Exit("tp4R be@2R", 4, be_r=2), Exit("tp6R be@2R", 6, be_r=2),
    Exit("no tp trail1R act1R", None, trail_r=1.0, act_r=1.0),
    Exit("tp6R trail1R act2R", 6, trail_r=1.0, act_r=2.0),
    Exit("tp4R stale10m", 4, stale_min=10),
]
FILTERS = ["none", "round25", "prevday", "prevweek", "anylevel"]


def day_table(t, b):
    """{day ordinal: (high, low)} from bid ticks on the chart clock."""
    d = t // DAY_MS
    days, start = np.unique(d, return_index=True)
    hi, lo = np.maximum.reduceat(b, start), np.minimum.reduceat(b, start)
    return {int(k): (float(h), float(l)) for k, h, l in zip(days, hi, lo)}


class Levels:
    def __init__(self, table):
        self.table, self.cache = table, {}
        self.days = sorted(table)

    def for_day(self, day):
        if day in self.cache:
            return self.cache[day]
        prev = [k for k in self.days if k < day]
        pd = list(self.table[prev[-1]]) if prev else []
        week = (day + 3) // 7                      # 1970-01-01 was a Thursday
        pw = [k for k in prev if (k + 3) // 7 == week - 1]
        pwl = [max(self.table[k][0] for k in pw), min(self.table[k][1] for k in pw)] if pw else []
        self.cache[day] = (pd, pwl)
        return self.cache[day]

    def on_level(self, kind, day, lo, hi):
        if kind == "none":
            return True
        pd, pw = self.for_day(day)
        hit_round = np.ceil(lo / 25.0) * 25.0 <= hi
        hit_day = any(lo <= v <= hi for v in pd)
        hit_week = any(lo <= v <= hi for v in pw)
        return {"round25": hit_round, "prevday": hit_day, "prevweek": hit_week,
                "anylevel": hit_round or hit_day or hit_week}[kind]


def filtered(m, sigs, levels, kind):
    out = []
    for j, c in sigs:
        lo, hi = sorted((float(c["theoretical_entry"]), float(c["sl"])))
        if levels.on_level(kind, int(m.t[j] // DAY_MS), lo, hi):
            out.append((j, c))
    return out


def dd_at_1pct(trades):
    eq, peak, worst = 1.0, 1.0, 0.0
    for t in sorted(trades, key=lambda q: q["fill_time"]):
        eq *= 1 + 0.01 * t["R"]
        peak = max(peak, eq)
        worst = max(worst, 1 - eq / peak)
    return round(100 * worst, 1)


def run_chunk(m, levels, commission, poll_ms=2000, ttl_ms=30 * MIN_MS):
    sigs = x.signals(m, poll_ms)
    result = {}
    for kind in FILTERS:
        use = filtered(m, sigs, levels, kind)
        for v in EXITS:
            trades, _ = x.simulate(m, use, v, ttl_ms, commission)
            result[(kind, v.name)] = trades
    return result, len(sigs), {k: len(filtered(m, sigs, levels, k)) for k in FILTERS}


def report(book, split_ms, out_dir=None):
    rows = []
    for (kind, ex), trades in book.items():
        s = x.summarise(f"{kind} | {ex}", trades, {}, split_ms)
        if not s.get("trades"):
            continue
        s["filter"], s["exit"], s["ddpct_1pct_risk"] = kind, ex, dd_at_1pct(trades)
        rows.append(s)
    return rows


def passes(r):
    return (r["netR_before_split"] > 0 and r["netR_after_split"] > 0 and r["net_price"] > 0
            and r["avgR_lo95"] > 0 and r["n_before"] >= 30 and r["n_after"] >= 15
            and r["trades"] >= 100)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--symbol", default="XAUUSD.ecn")
    ap.add_argument("--start", default="2026-06-01")
    ap.add_argument("--end", default="2026-12-15")
    ap.add_argument("--split", default="2026-11-01")
    ap.add_argument("--commission", type=float, default=0.05)
    ap.add_argument("--cache", default=str(HERE.parent / "artifacts" / "tick_cache"))
    ap.add_argument("--out", default=str(HERE.parent / "artifacts" / "levels_matrix_tick"))
    a = ap.parse_args()
    utc = lambda s: datetime.fromisoformat(s).replace(tzinfo=timezone.utc)
    start, end, cache = utc(a.start), utc(a.end), Path(a.cache)
    table = {}
    day = start - timedelta(days=14)               # lookback for the previous week
    while day < end:
        f = cache / f"{a.symbol}_{day:%Y%m%d}.npz"
        if f.exists():
            z = np.load(f)
            if len(z["t"]):
                table.update(day_table(z["t"], z["b"]))
        day += timedelta(days=1)
    levels = Levels(table)
    book, nsig, npass = {}, 0, {k: 0 for k in FILTERS}
    month = datetime(start.year, start.month, 1, tzinfo=timezone.utc)
    while month < end:
        nxt = datetime(month.year + (month.month == 12), month.month % 12 + 1, 1, tzinfo=timezone.utc)
        lo, hi = max(month, start), min(nxt, end)
        try:
            m = x.make_market(*x.load(a.symbol, lo, hi, cache))
        except SystemExit:
            print(f"{month:%Y-%m}: no ticks, skipped")
            month = nxt
            continue
        res, n, k = run_chunk(m, levels, a.commission)
        for key, tr in res.items():
            book.setdefault(key, []).extend(tr)
        nsig += n
        for kind in FILTERS:
            npass[kind] += k[kind]
        print(f"{month:%Y-%m}: ticks={len(m.t):,} signals={n}", flush=True)
        month = nxt
    print(f"\nsignals on a level: " + ", ".join(f"{k} {npass[k]}/{nsig}" for k in FILTERS[1:]))
    split_ms = utc(a.split).timestamp() * 1000
    rows = report(book, split_ms)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    x.write_csv(out / "levels_matrix.csv", rows)
    cols = ["filter", "exit", "trades", "netR", "avgR", "avgR_lo95", "netR_before_split", "n_before",
            "netR_after_split", "n_after", "net_price", "ddpct_1pct_risk"]
    base = {r["exit"]: r for r in rows if r["filter"] == "none"}
    for kind in FILTERS:
        print(f"\n=== filter: {kind}")
        print("  ".join(c.ljust(w) for c, w in zip(cols[1:], [26] + [8] * 10)))
        for r in sorted((r for r in rows if r["filter"] == kind), key=lambda q: -q["netR_before_split"]):
            print("  ".join(str(r[c]).ljust(w) for c, w in zip(cols[1:], [26] + [8] * 10)))
    winners = [r for r in rows if r["filter"] != "none" and passes(r)]
    print("\nPASS (positive before and after the split, in USD, 95% interval above zero):")
    for r in winners:
        b = base.get(r["exit"], {})
        print(f"  {r['filter']} | {r['exit']}: netR {r['netR']} (unfiltered same exit {b.get('netR')}), "
              f"USD {r['net_price']}, dd@1% {r['ddpct_1pct_risk']}%")
    if not winners:
        print("  none")


if __name__ == "__main__":
    main()
