"""SP2L XAUUSD: runner vs PythonTraderBot rules vs video-source rules, on ticks.

READ-ONLY towards MT5. Run sp2l_exit_matrix_tick.py first (downloads ticks).

PTB   = AlirezaSadabadi/PythonTraderBot, SP2L_Advanced_Bot_Optimized (commit
        ef66b8c). Not reproduced: news filter, risk-based / streak lot sizing.
video = transcript of the source video: order rests at the higher low within
        the first candles and follows it; trade with the EMA60 (M1); P-gap is
        any non-overlap (no 1.0 minimum); TP1 = 1R; optional "2X" second entry
        halfway to the stop with the same money risk, same SL and TP.
        Still not from the video: spike multiplier 1.5, max stop 10, 30 min TTL.

R: 1R = the money risked on one entry. A filled 2X trade risks 2R.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import sp2l_entry_matrix_tick as e
import sp2l_exit_matrix_tick as x
from sp2l_exit_matrix_tick import Exit, MIN_MS, cfg

HERE = Path(__file__).resolve().parent
TP1 = Exit("tp1R", 1)


def ema(values, span=60):
    a, out = 2 / (span + 1), np.empty(len(values))
    out[0] = values[0]
    for i in range(1, len(values)):
        out[i] = a * values[i] + (1 - a) * out[i - 1]
    return out


def khakestar_sl(m, i, buy, lookback=2000):
    """PTB: nearest swing before the spike, then the nearest older candle whose
    body crosses that level; its wick is the stop."""
    edge = m.low if buy else m.high
    s = 1 if buy else -1
    floor = max(1, i - lookback)
    for p in range(i - 2, floor, -1):
        if s * (edge[p - 1] - edge[p]) > 0 and s * (edge[p + 1] - edge[p]) > 0:
            for q in range(p - 1, floor - 1, -1):
                if min(m.open[q], m.close[q]) <= edge[p] <= max(m.open[q], m.close[q]):
                    return float(edge[q])
            return None
    return None


def ptb_structure(m, i, direction):
    if direction == "BUY":
        return m.low[i - 1] > m.low[i - 2] and m.low[i] > m.low[i - 1]
    return m.high[i - 1] < m.high[i - 2] and m.high[i] < m.high[i - 1]


def duration_exit(m, fill, buy, sl, tp, opened):
    """PTB time management: after 10 bars TP -> 50% of the distance, after 20
    bars -> 20%, after 30 bars close. SL unchanged."""
    s = 1 if buy else -1
    px = m.bid if buy else m.ask
    k0 = int(np.searchsorted(m.first, fill, side="right")) - 1
    current = tp
    for b in range(k0, len(m.first)):
        i0, i1 = max(int(m.first[b]), fill + 1), int(m.end[b])
        if i0 >= i1:
            continue
        age = (int(m.bar_time[b]) - int(m.bar_time[k0])) // 60
        if age >= 30:
            return i0, s * (float(px[i0]) - opened)
        seg = px[i0:i1]
        targets = np.full(len(seg), current)
        if age >= 10:
            want = opened + (tp - opened) * (0.2 if age >= 20 else 0.5)
            ok = x.first_true(s * seg < s * want)      # broker accepts it only ahead of price
            if ok is not None:
                targets[ok:] = want
                current = want
        hit_sl = x.first_true(s * seg <= s * sl + 1e-9)
        hit_tp = x.first_true(s * seg >= s * targets - 1e-9)
        if hit_sl is not None and (hit_tp is None or hit_sl < hit_tp):
            return i0 + hit_sl, s * (float(seg[hit_sl]) - opened)
        if hit_tp is not None:
            return i0 + hit_tp, s * (float(targets[hit_tp]) - opened)
    return None


def second_entry(m, fill, exit_i, buy, entry, sl, exit_price):
    """P&L per unit of the 2X order, or None if price never reached it."""
    s = 1 if buy else -1
    level = entry + 0.5 * (sl - entry)
    book = (m.ask if buy else m.bid)[fill + 1:exit_i + 1]
    j = x.first_true(s * book <= s * level + 1e-9)
    if j is None:
        return None
    return s * (exit_price - float(book[j]))


def finish(m, fill, buy, entry, sl, price, manage, two_x, commission):
    """Return (exit_tick, pnl in USD at 0.01 base lot, R)."""
    risk = abs(entry - sl)
    if manage == "current":
        done = x.manage(m, fill, buy, entry, sl, x.VARIANTS[0], price)
    elif manage == "ptb":
        tp = entry + (1 if buy else -1) * risk
        done = duration_exit(m, fill, buy, sl, tp, price)
    else:
        done = x.manage(m, fill, buy, entry, sl, TP1, price)
    if done is None:
        return None
    exit_i, pnl = done
    usd, r = pnl - commission, (pnl - commission) / risk
    if two_x:
        exit_price = price + (pnl if buy else -pnl)
        pnl2 = second_entry(m, fill, exit_i, buy, entry, sl, exit_price)
        if pnl2 is not None:                  # half the stop distance, so 2x the lot
            usd += 2 * (pnl2 - commission)
            r += (pnl2 - commission) / (risk / 2)
    return exit_i, usd, r


def run(m, found, sigs, trend, spec, commission):
    """One position or pending order at a time."""
    trades, busy = [], -1
    ttl = 30 * MIN_MS
    hours = (m.t // 3_600_000) % 24
    items = sigs if spec["entry"] == "runner" else found[spec["pgap"]]
    for item in items:
        if spec["entry"] == "runner":
            j, c = item
            if j <= busy:
                continue
            buy = c["direction"] == "BUY"
            entry, sl = float(c["theoretical_entry"]), float(c["sl"])
            if (buy and entry >= m.ask[j]) or (not buy and entry <= m.bid[j]):
                continue
            stop_at = int(np.searchsorted(m.t, m.t[j] + ttl, side="right"))
            seg = (m.ask if buy else m.bid)[j + 1:stop_at]
            hit = x.first_true(seg <= entry + 1e-9) if buy else x.first_true(seg >= entry - 1e-9)
            if hit is None:
                busy = stop_at - 1
                continue
            fill, price = j + 1 + hit, float(seg[hit])
        else:
            i, direction = item
            if i + 1 >= len(m.first) or int(m.first[i + 1]) <= busy:
                continue
            buy = direction == "BUY"
            near = float(m.low[i] if buy else m.high[i])
            if spec.get("ema") and (near <= trend[i] if buy else near >= trend[i]):
                continue
            if spec.get("structure") and not ptb_structure(m, i, direction):
                continue
            if spec.get("session"):
                lo, hi = spec["session"]
                if not lo <= hours[m.first[i + 1]] < hi:
                    continue
            stop = None
            if spec.get("khakestar"):
                stop = khakestar_sl(m, i, buy)
                if stop is None:
                    continue
            fill, entry, sl, price, _, end = e.rest_order(
                m, i, buy, spec["follow"], spec["bars"], ttl,
                sl=stop, max_sl=spec.get("max_sl"), retry=True)
            if fill is None:
                busy = max(busy, end)
                continue
        done = finish(m, fill, buy, entry, sl, price, spec["manage"], spec.get("two_x"), commission)
        if done is None:
            break
        busy, usd, r = done
        trades.append({"fill_time": int(m.t[fill]), "pnl_price": usd, "R": r})
    return trades


# PTB converts server time to UTC with a fixed +3, so its 00-06 UTC is server 03-09.
PTB = dict(entry="rest", pgap=1.0, follow=False, bars=1, ema=True, structure=True,
           khakestar=True, max_sl=20.0, session=(3, 9), manage="ptb")
VIDEO = dict(entry="rest", pgap=0.0, follow=True, bars=None, ema=True, manage="tp1R")
SPECS = {
    "runner (current exit)": dict(entry="runner", manage="current"),
    "runner + tp1R + 2X": dict(entry="runner", manage="tp1R", two_x=True),
    "PTB as configured": PTB,
    "PTB all hours": {**PTB, "session": None},
    "PTB plain 1R": {**PTB, "manage": "tp1R"},
    "video follow tp1R": VIDEO,
    "video follow tp1R + 2X": {**VIDEO, "two_x": True},
    "video first tp1R": {**VIDEO, "follow": False},
    "video first tp1R + 2X": {**VIDEO, "follow": False, "two_x": True},
}


# Time windows named in the time-analysis video, chart (broker) clock. Fixed here,
# before any result was seen. The video gives no window list specific to gold, so
# these are descriptive only and are not used to filter trades.
WINDOWS = [("08-09", 8, 9), ("10-13", 10, 13), ("13-15:30", 13, 15.5), ("15:30-16:30", 15.5, 16.5),
           ("16:30-18", 16.5, 18), ("18-21", 18, 21), ("21-23", 21, 23)]


def by_window(trades, m_t_unused=None):
    out = {}
    for name, lo, hi in WINDOWS:
        sel = [t for t in trades if lo <= ((t["fill_time"] // 60000) % 1440) / 60 < hi]
        out[name] = (len(sel), round(sum(t["R"] for t in sel), 1))
    rest = [t for t in trades if not any(lo <= ((t["fill_time"] // 60000) % 1440) / 60 < hi for _, lo, hi in WINDOWS)]
    out["other"] = (len(rest), round(sum(t["R"] for t in rest), 1))
    return out


def all_setups(m):
    saved, out = cfg.P_GAP_PRICE, {}
    try:
        for gap in (0.0, 1.0):
            cfg.P_GAP_PRICE = gap
            out[gap] = e.setups(m)
    finally:
        cfg.P_GAP_PRICE = saved
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--symbol", default="XAUUSD.ecn")
    ap.add_argument("--start", default="2026-09-01")
    ap.add_argument("--end", default="2026-12-15")
    ap.add_argument("--split", default="2026-11-01")
    ap.add_argument("--only", help="comma separated variant names to run; default all")
    ap.add_argument("--commission", type=float, default=0.05)
    ap.add_argument("--cache", default=str(HERE.parent / "artifacts" / "tick_cache"))
    ap.add_argument("--out", default=str(HERE.parent / "artifacts" / "sources_matrix_tick"))
    a = ap.parse_args()
    utc = lambda s: datetime.fromisoformat(s).replace(tzinfo=timezone.utc)
    m = x.make_market(*x.load(a.symbol, utc(a.start), utc(a.end), Path(a.cache)))
    print(f"data: {x.day_of(m.t[0])} .. {x.day_of(m.t[-1])}  ticks={len(m.t):,}")
    split_ms = utc(a.split).timestamp() * 1000
    sigs, found, trend = x.signals(m, 2000), all_setups(m), ema(m.close)
    rows, windows = [], {}
    keep = {n.strip() for n in a.only.split(",")} if a.only else set(SPECS)
    unknown = keep - set(SPECS)
    if unknown:
        raise SystemExit(f"unknown variant(s): {sorted(unknown)}")
    for name, spec in SPECS.items():
        if name not in keep:
            continue
        trades = run(m, found, sigs, trend, spec, a.commission)
        windows[name] = by_window(trades)
        rows.append(x.summarise(name, trades, {}, split_ms))
        print(f"done: {name}", flush=True)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    x.write_csv(out / f"sources_matrix_{a.start}_{a.end}.csv", rows)
    cols = ["variant", "trades", "win%", "netR", "avgR", "avgR_lo95", "avgR_hi95", "maxDD_R",
            "netR_before_split", "netR_after_split", "pos_months", "net_price"]
    width = {c: max(len(c), *(len(str(r.get(c, ""))) for r in rows)) for c in cols}
    print("\n" + "  ".join(c.ljust(width[c]) for c in cols))
    for r in rows:
        print("  ".join(str(r.get(c, "")).ljust(width[c]) for c in cols))
    print("\nnetR (trades) per source time window, by fill time on the chart clock; descriptive only")
    names = [w[0] for w in WINDOWS] + ["other"]
    print("  ".join(["variant".ljust(24)] + [n.ljust(12) for n in names]))
    for v, w in windows.items():
        print("  ".join([v.ljust(24)] + [f"{w[n][1]:+.1f} ({w[n][0]})".ljust(12) for n in names]))
    passed = [r["variant"] for r in rows if r.get("netR_before_split", 0) > 0
              and r.get("netR_after_split", 0) > 0 and r.get("net_price", 0) > 0]
    print(f"\npositive in BOTH periods and in USD: {passed or 'none'}")


if __name__ == "__main__":
    main()
