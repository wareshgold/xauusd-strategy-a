"""SP2L XAUUSD: entry variants x exit variants on ticks. READ-ONLY towards MT5.

Same setup detector as the runner (3-candle spike + P-gap). What changes is
where and when the limit order rests. SELL mirrors BUY.

  current    runner: wait until price breaks the previous candle's low, then
             limit at the low-so-far
  follow     limit rests at the last higher low BEFORE the break, and moves up
             with each new higher low (source visual candidate, not canonical)
  first      limit rests at the low of the setup's last candle and never moves
  *-3c       same, cancelled if not filled within 3 candles

Stop = extreme of the pre-breakout candle (as the runner).
"tp D" = AB=CD target from the project decision record: fill + (B - A).
Orders expire after 30 minutes; one order or position at a time.

Run sp2l_exit_matrix_tick.py first (it downloads the ticks).
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import sp2l_exit_matrix_tick as x
from sp2l_exit_matrix_tick import Exit, MIN_MS, cfg

HERE = Path(__file__).resolve().parent
EXITS = [
    Exit(x.CURRENT, 4, trail=0.4, act=0.4),
    Exit("tp1R", 1),
    Exit("tp D (AB=CD)", None),
    Exit("tp4R", 4),
    Exit("tp6R", 6),
]
RESTING = [("follow", True, None), ("follow-3c", True, 3), ("first", False, None), ("first-3c", False, 3)]


def setups(m):
    """[(index of the setup's last candle, direction)] from completed bars."""
    keys = ("time", "open", "high", "low", "close")
    cols = (m.bar_time, m.open, m.high, m.low, m.close)
    bars = [dict(zip(keys, row)) for row in zip(*(c.tolist() for c in cols))]
    out = []
    for i in range(2, len(bars) - 1):
        found = cfg.detect(bars[i - 2:i + 1], "XAUUSD")
        if found:
            out.append((i, found["direction"]))
    return out


def rest_order(m, i, buy, follow, max_bars, ttl_ms, sl=None, max_sl=None, retry=False):
    """Work one resting limit. Returns (fill_tick, entry, sl, price_open, D, end_tick).

    fill_tick is None when nothing filled; end_tick is then the last tick on
    which an order was working, or -1 if none was ever accepted.
    """
    s = 1 if buy else -1
    near = m.low if buy else m.high            # pullback side of a candle
    book = m.ask if buy else m.bid             # side that fills the limit
    if sl is None:
        sl = float(m.low[i - 2] if buy else m.high[i - 2])
    max_sl = cfg.MAX_SL_DISTANCE if max_sl is None else max_sl
    wanted, live, placed_at, last = float(near[i]), None, None, -1
    for k in range(i + 1, len(m.first)):
        if max_bars is not None and k > i + max_bars:
            break
        i0, i1 = int(m.first[k]), int(m.end[k])
        if follow and s * (float(near[k - 1]) - wanted) > 0:
            wanted = float(near[k - 1])
        if placed_at is not None and m.t[i0] > placed_at + ttl_ms:
            break
        risk = s * (wanted - sl)
        if risk <= 0 or risk > max_sl:
            break                               # the runner discards such setups
        start = i0
        if wanted != live:
            ok = s * (book[i0:i1] if retry else book[i0:i0 + 1]) > s * wanted + 1e-9
            j = x.first_true(ok)
            if j is not None:
                live, start = wanted, i0 + j    # accepted by the broker
                if placed_at is None:
                    placed_at = int(m.t[start])
        if live is None:
            continue
        stop_at = i1 if placed_at is None else min(i1, int(np.searchsorted(m.t, placed_at + ttl_ms, side="right")))
        seg = book[start + 1:stop_at]
        hit = x.first_true(seg <= live + 1e-9) if buy else x.first_true(seg >= live - 1e-9)
        if hit is not None:
            f = start + 1 + hit
            price = float(seg[hit])
            so_far = m.bid[i0:f + 1]
            if buy:
                b_point = max(float(m.high[i - 1:k].max()), float(so_far.max()))
                a_point = float(m.low[i - 2])
            else:
                b_point = min(float(m.low[i - 1:k].min()), float(so_far.min()))
                a_point = float(m.high[i - 2])
            d_target = price + (b_point - a_point)      # signed, so SELL mirrors
            return f, live, sl, price, d_target, f
        last = max(last, stop_at - 1)
        if stop_at < i1:
            break
    return None, None, sl, None, None, last


def simulate_resting(m, found, v, follow, max_bars, ttl_ms, commission):
    trades, busy_until = [], -1
    for i, direction in found:
        if i + 1 >= len(m.first) or int(m.first[i + 1]) <= busy_until:
            continue
        buy = direction == "BUY"
        fill, entry, sl, price, d_target, end = rest_order(m, i, buy, follow, max_bars, ttl_ms)
        if fill is None:
            busy_until = max(busy_until, end)
            continue
        done = x.manage(m, fill, buy, entry, sl, v, price, d_target if v.name.startswith("tp D") else None)
        if done is None:
            break
        exit_i, pnl = done
        busy_until = exit_i
        risk = abs(entry - sl)
        trades.append({"fill_time": int(m.t[fill]), "pnl_price": pnl - commission, "R": (pnl - commission) / risk})
    return trades


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--symbol", default="XAUUSD.ecn")
    ap.add_argument("--start", default="2026-09-01")
    ap.add_argument("--end", default="2026-12-15")
    ap.add_argument("--split", default="2026-11-01")
    ap.add_argument("--commission", type=float, default=0.05)
    ap.add_argument("--cache", default=str(HERE.parent / "artifacts" / "tick_cache"))
    ap.add_argument("--out", default=str(HERE.parent / "artifacts" / "entry_matrix_tick"))
    a = ap.parse_args()
    utc = lambda s: datetime.fromisoformat(s).replace(tzinfo=timezone.utc)
    m = x.make_market(*x.load(a.symbol, utc(a.start), utc(a.end), Path(a.cache)))
    print(f"data: {x.day_of(m.t[0])} .. {x.day_of(m.t[-1])}  ticks={len(m.t):,}")
    split_ms = utc(a.split).timestamp() * 1000
    ttl_ms = 30 * MIN_MS
    rows = []
    sigs = x.signals(m, 2000)
    for v in EXITS:
        if not v.name.startswith("tp D"):
            trades, _ = x.simulate(m, sigs, v, ttl_ms, a.commission)
            rows.append(x.summarise(f"current | {v.name}", trades, {}, split_ms))
    print("done: current", flush=True)
    found = setups(m)
    print(f"setups: {len(found)}")
    for name, follow, max_bars in RESTING:
        for v in EXITS:
            trades = simulate_resting(m, found, v, follow, max_bars, ttl_ms, a.commission)
            rows.append(x.summarise(f"{name} | {v.name}", trades, {}, split_ms))
        print(f"done: {name}", flush=True)
    rows.sort(key=lambda r: r.get("avgR", -1e9), reverse=True)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    x.write_csv(out / f"entry_matrix_{a.start}_{a.end}.csv", rows)
    cols = ["variant", "trades", "win%", "netR", "avgR", "avgR_lo95", "avgR_hi95", "maxDD_R",
            "netR_before_split", "netR_after_split", "pos_months", "net_price"]
    width = {c: max(len(c), *(len(str(r.get(c, ""))) for r in rows)) for c in cols}
    print("\n" + "  ".join(c.ljust(width[c]) for c in cols))
    for r in rows:
        print("  ".join(str(r.get(c, "")).ljust(width[c]) for c in cols))
    passed = [r["variant"] for r in rows if r.get("netR_before_split", 0) > 0
              and r.get("netR_after_split", 0) > 0 and r.get("net_price", 0) > 0]
    print(f"\npositive in BOTH periods and in USD: {passed or 'none'}")


if __name__ == "__main__":
    main()
