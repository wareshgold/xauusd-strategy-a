"""SP2L V3.1 XAUUSD: tick-level runner emulation + exit-strategy matrix.

READ-ONLY towards MT5: it only downloads ticks. It never sends, changes or
cancels orders. Put it in the repo's scripts/ folder (it imports the runner's
own config and trailing helpers, so signal geometry cannot drift).

Emulated like the live runner:
  * polls every 2 s and sees only the forming M1 bar as it was at that moment
  * SELL LIMIT at the high-so-far (BUY: low-so-far); rejected if not placeable
  * one pending order OR position at a time; pending order expires after 30 min
  * an order fills only if a later tick really reaches it, at that tick's
    price (the demo account gives price improvement; --fill limit removes it)
  * exits on bid/ask ticks; trailing moves once per completed M1 bar
Not emulated: restarts, disconnects, broker rejections, stop slippage beyond
the recorded tick, swap.
"""
from __future__ import annotations

import argparse, csv, sys, time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sp2l_v3_1_rr4_act40_config as cfg
from sp2l_trailing_rules import trailing_sl_is_placeable

MIN_MS = 60_000


# ---------------------------------------------------------------- data ----
def fetch_day(mt5, symbol, day, tries=4):
    """A first request for old history often fails while the terminal syncs."""
    for attempt in range(tries):
        t = mt5.copy_ticks_range(symbol, day, day + timedelta(days=1), mt5.COPY_TICKS_ALL)
        if t is not None:
            return t
        if attempt + 1 < tries:
            time.sleep(3 * (attempt + 1))
    return None


def download(symbol, start, end, cache: Path, mt5_path=None):
    """One .npz per day, so an interrupted download resumes."""
    import MetaTrader5 as mt5
    cache.mkdir(parents=True, exist_ok=True)
    if not (mt5.initialize(path=mt5_path) if mt5_path else mt5.initialize()):
        raise SystemExit(f"MT5 initialize failed: {mt5.last_error()}")
    try:
        if not mt5.symbol_select(symbol, True):
            raise SystemExit(f"symbol not available: {symbol}")
        day, failed = start, []
        while day < end:
            f = cache / f"{symbol}_{day:%Y%m%d}.npz"
            unfinished = day + timedelta(days=2) > datetime.now(timezone.utc)
            if unfinished or not f.exists():
                t = fetch_day(mt5, symbol, day)
                if t is None:
                    failed.append(f"{day:%F}")
                    print(f"{day:%F}: FAILED {mt5.last_error()}", flush=True)
                    day += timedelta(days=1)
                    continue
                if len(t):
                    keep = (t["bid"] > 0) & (t["ask"] > 0) & (t["time_msc"] < int((day + timedelta(days=1)).timestamp() * 1000))
                    np.savez_compressed(f, t=t["time_msc"][keep], b=t["bid"][keep], a=t["ask"][keep])
                print(f"{day:%F}: {len(t)} ticks", flush=True)
            day += timedelta(days=1)
        if failed:
            print(f"WARNING: no ticks for {len(failed)} day(s): {', '.join(failed)}", flush=True)
    finally:
        mt5.shutdown()


def load(symbol, start, end, cache: Path):
    parts, day = [], start
    while day < end:
        f = cache / f"{symbol}_{day:%Y%m%d}.npz"
        if f.exists():
            z = np.load(f)
            parts.append((z["t"], z["b"], z["a"]))
        day += timedelta(days=1)
    if not parts:
        raise SystemExit("no tick data found")
    return tuple(np.concatenate([p[i] for p in parts]) for i in range(3))


@dataclass
class Market:
    t: np.ndarray      # tick time, ms, broker/server clock
    bid: np.ndarray
    ask: np.ndarray
    first: np.ndarray  # first tick index of each M1 bar
    end: np.ndarray    # one past the last tick index
    bar_time: np.ndarray
    high: np.ndarray   # bid-based, like MT5 bars
    low: np.ndarray
    open: np.ndarray
    close: np.ndarray


def make_market(t, bid, ask) -> Market:
    minute = t // MIN_MS
    first = np.flatnonzero(np.r_[True, minute[1:] != minute[:-1]])
    end = np.r_[first[1:], len(t)]
    return Market(t, bid, ask, first, end, minute[first] * 60,
                  np.maximum.reduceat(bid, first), np.minimum.reduceat(bid, first),
                  bid[first], bid[end - 1])


# ------------------------------------------------------------- signals ----
def signals(m: Market, poll_ms: int, window: int = 30):
    """Replay the runner's polling. Returns [(tick_index, candidate_dict)].

    Inside one bar the detector's answer can only change on the first poll,
    on the first poll above the previous high, and on the first poll below the
    previous low, so only those polls are evaluated.
    """
    def bar(k):
        return {"time": int(m.bar_time[k]), "open": m.open[k], "high": m.high[k],
                "low": m.low[k], "close": m.close[k]}

    out, last_key, done = [], None, []
    for k in range(len(m.first)):
        i0, i1 = m.first[k], m.end[k]
        if len(done) >= 5:
            start_ms = int(m.bar_time[k]) * 1000
            polls = np.arange(start_ms, start_ms + MIN_MS, poll_ms)
            idx = i0 + np.searchsorted(m.t[i0:i1], polls, side="right") - 1
            idx = np.unique(idx[idx >= i0])
            if len(idx):
                hi = np.maximum.accumulate(m.bid[i0:i1])[idx - i0]
                lo = np.minimum.accumulate(m.bid[i0:i1])[idx - i0]
                prev = done[-1]
                look = {0}
                for hit in (hi > prev["high"], lo < prev["low"]):
                    if hit.any():
                        look.add(int(np.argmax(hit)))
                for n in sorted(look):
                    j = int(idx[n])
                    forming = {"time": int(m.bar_time[k]), "open": m.open[k],
                               "high": hi[n], "low": lo[n], "close": m.bid[j]}
                    c = cfg.find_latest_candidate(done[-(window - 1):] + [forming], "XAUUSD")
                    if c is None:
                        continue
                    key = (c["trigger_time"], c["direction"])
                    if key == last_key:
                        continue
                    last_key = key
                    out.append((j, c))
        done.append(bar(k))
        if len(done) > window:
            del done[0]
    return out


# --------------------------------------------------------------- exits ----
@dataclass(frozen=True)
class Exit:
    name: str
    tp_r: float | None = 4.0
    trail: float | None = None      # trail distance, price units
    trail_r: float | None = None    # trail distance, multiple of risk
    act: float | None = None        # activation, price units
    act_r: float | None = None      # activation, multiple of risk
    be_r: float | None = None       # move SL to entry after this many R
    part_r: float | None = None     # close part of the position at this many R
    part_frac: float = 0.5          # fraction closed at part_r (needs extra volume)
    sl_frac: float = 1.0            # initial stop as a fraction of the signal risk
    swing: int | None = None        # trail behind the extreme of the last N bars
    atr: float | None = None        # trail distance, multiple of 14-bar M1 range
    steps: tuple = ()               # ((reached_R, locked_R), ...)
    max_min: float | None = None    # close at market after this many minutes
    stale_min: float | None = None  # close if not in profit after this many minutes


CURRENT = "CURRENT tp4R trail0.4 act0.4"
STEPS = ((2, 1), (3, 2), (4, 3), (5, 4))
VARIANTS = [
    Exit(CURRENT, 4, trail=0.4, act=0.4),
    # fixed targets
    Exit("fixed tp3R", 3),
    Exit("fixed tp4R", 4),
    Exit("fixed tp6R", 6),
    Exit("fixed tp8R", 8),
    # late trailing
    Exit("tp4R trail1R act2R", 4, trail_r=1.0, act_r=2.0),
    Exit("tp6R trail1R act2R", 6, trail_r=1.0, act_r=2.0),
    Exit("tp6R trail2R act2R", 6, trail_r=2.0, act_r=2.0),
    Exit("no tp trail1R act1R", None, trail_r=1.0, act_r=1.0),
    # step lock and breakeven
    Exit("tp6R step 2>1 3>2 4>3", 6, steps=STEPS),
    Exit("tp4R step 2>0.5 3>1.5", 4, steps=((2, 0.5), (3, 1.5))),
    Exit("tp4R be@2R", 4, be_r=2),
    Exit("tp6R be@2R", 6, be_r=2),
    Exit("part 50%@2R rest tp6R be@2R", 6, be_r=2, part_r=2),
    # market-structure and volatility trailing
    Exit("tp6R swing5 act1R", 6, swing=5, act_r=1.0),
    Exit("tp6R swing10 act1R", 6, swing=10, act_r=1.0),
    Exit("no tp swing20 act1R", None, swing=20, act_r=1.0),
    Exit("tp6R atr3 act1R", 6, atr=3.0, act_r=1.0),
    Exit("tp6R atr5 act1R", 6, atr=5.0, act_r=1.0),
    # smaller initial stop (R is still measured on the signal risk)
    Exit("tp4R sl0.5", 4, sl_frac=0.5),
    Exit("tp4R sl0.7", 4, sl_frac=0.7),
    Exit("tp3R sl0.5", 3, sl_frac=0.5),
    # time based
    Exit("tp4R stale10m", 4, stale_min=10),
    Exit("tp4R stale20m", 4, stale_min=20),
    Exit("tp4R max30m", 4, max_min=30),
    Exit("tp4R max60m", 4, max_min=60),
    Exit("CURRENT + stale10m", 4, trail=0.4, act=0.4, stale_min=10),
]


def first_true(mask):
    return int(np.argmax(mask)) if mask.any() else None


def manage(m: Market, fill: int, buy: bool, entry: float, sl: float, v: Exit, price_open=None, tp_price=None):
    """Return (exit_index, pnl in price units per unit volume) or None if open.

    SL/TP levels come from the signal entry; trailing, breakeven and P&L are
    measured from the real fill price, like the runner.
    """
    s = 1 if buy else -1
    px = m.bid if buy else m.ask                    # price that closes the trade
    risk = abs(entry - sl)
    tp = None if v.tp_r is None else entry + s * v.tp_r * risk
    if tp_price is not None:
        tp = tp_price
    dist = v.trail if v.trail is not None else (v.trail_r * risk if v.trail_r else None)
    act = v.act if v.act is not None else (v.act_r * risk if v.act_r is not None else None)
    opened = entry if price_open is None else price_open
    sl = entry - s * v.sl_frac * risk
    stop, extreme = sl, opened
    part_px = None if v.part_r is None else entry + s * v.part_r * risk
    part_done = False

    def result(j, price):
        pnl = s * (price - opened)
        if part_done:
            pnl = v.part_frac * s * (part_px - opened) + (1 - v.part_frac) * pnl
        return j, pnl

    k = int(np.searchsorted(m.first, fill, side="right")) - 1
    if v.atr is not None and k > 0:
        dist = v.atr * float(np.mean(m.high[max(0, k - 14):k] - m.low[max(0, k - 14):k]))
    t0 = int(m.t[fill])
    stale_done = False
    for b in range(k, len(m.first)):
        i0, i1 = max(int(m.first[b]), fill + 1), int(m.end[b])
        if i0 >= i1:
            continue
        # management uses the previous completed bar, only if it opened after the fill
        want = None
        if b - 1 > k:
            extreme = max(extreme, m.high[b - 1]) if buy else min(extreme, m.low[b - 1])
        move = s * (extreme - opened)
        if dist is not None and move >= act and move > 0:
            want = extreme - s * dist
        levels = [] if want is None else [want]
        if v.be_r is not None and move >= v.be_r * risk:
            levels.append(opened)
        levels += [opened + s * lock * risk for reach, lock in v.steps if move >= reach * risk]
        if v.swing is not None and b - 1 > k and move >= act:
            lo = max(0, b - v.swing)                # 0.2 covers the spread
            levels.append(m.low[lo:b].min() - 0.2 if buy else m.high[lo:b].max() + 0.2)
        want = (max(levels) if buy else min(levels)) if levels else None
        seg = px[i0:i1]
        stops = np.full(len(seg), stop)
        if want is not None and s * (want - stop) > 1e-9:
            ok = first_true(seg > want + 1e-9) if buy else first_true(seg < want - 1e-9)
            if ok is not None:                      # broker accepts it only on the right side
                assert trailing_sl_is_placeable("BUY" if buy else "SELL", want,
                                                seg[ok] if buy else 0.01,
                                                seg[ok] if not buy else 0.01, 0.0)
                stops[ok:] = want
                stop = want
        hit_sl = first_true(seg <= stops + 1e-9) if buy else first_true(seg >= stops - 1e-9)
        hit_tp = None
        if tp is not None:
            hit_tp = first_true(seg >= tp - 1e-9) if buy else first_true(seg <= tp + 1e-9)
        if part_px is not None and not part_done:
            hp = first_true(seg >= part_px - 1e-9) if buy else first_true(seg <= part_px + 1e-9)
            if hp is not None and (hit_sl is None or hp < hit_sl):
                part_done = True
        timed = None
        if v.max_min is not None:
            timed = first_true(m.t[i0:i1] >= t0 + v.max_min * MIN_MS)
        if v.stale_min is not None and not stale_done:
            h = first_true(m.t[i0:i1] >= t0 + v.stale_min * MIN_MS)
            if h is not None:
                stale_done = True
                if s * (seg[h] - opened) <= 0:
                    timed = h if timed is None else min(timed, h)
        if timed is not None and (hit_sl is None or timed < hit_sl) and (hit_tp is None or timed < hit_tp):
            return result(i0 + timed, float(seg[timed]))
        if hit_sl is not None and (hit_tp is None or hit_sl < hit_tp):
            return result(i0 + hit_sl, float(seg[hit_sl]))   # stop fills at market
        if hit_tp is not None:
            return result(i0 + hit_tp, tp)                    # limit fills at its price
    return None


def simulate(m: Market, sigs, v: Exit, ttl_ms: float, commission: float, improve: bool = True):
    trades, busy_until = [], -1
    stats = {"signals": len(sigs), "busy": 0, "not_placeable": 0, "expired": 0, "open": 0}
    for j, c in sigs:
        if j <= busy_until:
            stats["busy"] += 1
            continue
        buy = c["direction"] == "BUY"
        entry, sl = float(c["theoretical_entry"]), float(c["sl"])
        if (buy and entry >= m.ask[j]) or (not buy and entry <= m.bid[j]):
            stats["not_placeable"] += 1
            continue
        stop_at = int(np.searchsorted(m.t, m.t[j] + ttl_ms, side="right"))
        seg = (m.ask if buy else m.bid)[j + 1:stop_at]
        f = first_true(seg <= entry + 1e-9) if buy else first_true(seg >= entry - 1e-9)
        if f is None:
            stats["expired"] += 1
            busy_until = stop_at - 1
            continue
        fill = j + 1 + f
        # the fill tick itself may already be beyond the stop (gap)
        price_open = float(seg[f]) if improve else entry
        done = manage(m, fill, buy, entry, sl, v, price_open)
        if done is None:
            stats["open"] += 1
            break
        x, pnl = done
        busy_until = x
        risk = abs(entry - sl)
        trades.append({"signal_time": int(m.t[j]), "fill_time": int(m.t[fill]), "exit_time": int(m.t[x]),
                       "direction": c["direction"], "entry": entry, "fill": price_open, "sl": sl, "risk": risk,
                       "pnl_price": pnl - commission, "R": (pnl - commission) / risk})
    return trades, stats


# -------------------------------------------------------------- report ----
def day_of(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).date()


def bootstrap_ci(trades, n=2000, seed=1):
    """95% interval of average R, resampling whole days."""
    days = {}
    for t in trades:
        d = days.setdefault(day_of(t["fill_time"]), [0.0, 0])
        d[0] += t["R"]; d[1] += 1
    if len(days) < 5:
        return float("nan"), float("nan")
    a = np.array(list(days.values()))
    pick = np.random.default_rng(seed).integers(0, len(a), (n, len(a)))
    s = a[pick].sum(axis=1)
    return tuple(np.percentile(s[:, 0] / s[:, 1], [2.5, 97.5]))


def month_score(trades):
    months = {}
    for t in trades:
        d = day_of(t["fill_time"])
        months[(d.year, d.month)] = months.get((d.year, d.month), 0.0) + t["R"]
    return f"{sum(x > 0 for x in months.values())}/{len(months)}"


def summarise(name, trades, stats, split_ms):
    r = np.array([t["R"] for t in trades])
    if not len(r):
        return {"variant": name, "trades": 0, **stats}
    eq = np.cumsum(r)
    loss = -r[r < 0].sum()
    lo, hi = bootstrap_ci(trades)
    old = [t["R"] for t in trades if t["fill_time"] < split_ms]
    new = [t["R"] for t in trades if t["fill_time"] >= split_ms]
    return {"variant": name, "trades": len(r), "win%": round(100 * float((r > 0).mean()), 1),
            "netR": round(float(r.sum()), 2), "avgR": round(float(r.mean()), 4),
            "avgR_lo95": round(float(lo), 4), "avgR_hi95": round(float(hi), 4),
            "PF": round(float(r[r > 0].sum() / loss), 2) if loss else None,
            "maxDD_R": round(float((np.maximum.accumulate(np.r_[0, eq]) - np.r_[0, eq]).max()), 2),
            "net_price": round(sum(t["pnl_price"] for t in trades), 2),
            "netR_before_split": round(sum(old), 2), "n_before": len(old),
            "netR_after_split": round(sum(new), 2), "n_after": len(new),
            "pos_months": month_score(trades), **stats}


def write_csv(path, rows):
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader(); w.writerows(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--symbol", default="XAUUSD.ecn")
    ap.add_argument("--start", default="2026-09-01")
    ap.add_argument("--end", default="2026-12-15")
    ap.add_argument("--split", default="2026-11-01", help="date the current config was frozen")
    ap.add_argument("--commission", type=float, default=0.05, help="round trip, price units (0.05$ per 0.01 lot)")
    ap.add_argument("--poll", type=float, default=2.0)
    ap.add_argument("--fill", choices=["tick", "limit"], default="tick",
                    help="tick: fill at the market price that reached the limit; limit: no improvement")
    ap.add_argument("--ttl-min", type=float, default=30.0, help="0 = pending orders never expire")
    ap.add_argument("--mt5-path")
    ap.add_argument("--cache", default=str(HERE.parent / "artifacts" / "tick_cache"))
    ap.add_argument("--out", default=str(HERE.parent / "artifacts" / "exit_matrix_tick"))
    ap.add_argument("--no-download", action="store_true")
    ap.add_argument("--download-only", action="store_true", help="fetch the ticks and stop, without running any matrix")
    a = ap.parse_args()
    utc = lambda s: datetime.fromisoformat(s).replace(tzinfo=timezone.utc)
    start, end, cache, out = utc(a.start), utc(a.end), Path(a.cache), Path(a.out)
    if not a.no_download:
        download(a.symbol, start, end, cache, a.mt5_path)
        if a.download_only:
            print("download finished; nothing was simulated")
            return
    m = make_market(*load(a.symbol, start, end, cache))
    print(f"data: {day_of(m.t[0])} .. {day_of(m.t[-1])}  ticks={len(m.t):,}  M1 bars={len(m.first):,}")
    print("building signals (takes a few minutes)...", flush=True)
    sigs = signals(m, int(a.poll * 1000))
    print(f"signals: {len(sigs)}")
    ttl_ms = a.ttl_min * MIN_MS if a.ttl_min > 0 else 10 ** 12
    split_ms = utc(a.split).timestamp() * 1000
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for v in VARIANTS:
        trades, stats = simulate(m, sigs, v, ttl_ms, a.commission, a.fill == "tick")
        rows.append(summarise(v.name, trades, stats, split_ms))
        if v.name == CURRENT:
            new = [t["pnl_price"] for t in trades if t["fill_time"] >= split_ms]
            check = (f"CHECK against MT5 history since {a.split} (0.01 lot): trades {len(new)} "
                     f"wins {sum(x > 0 for x in new)} net_usd {round(sum(new), 2)}")
            write_csv(out / "current_trades.csv", [
                {**t, **{k: datetime.fromtimestamp(t[k] / 1000, timezone.utc).strftime("%F %T")
                         for k in ("signal_time", "fill_time", "exit_time")}} for t in trades])
        print(f"  done: {v.name}", flush=True)
    rows.sort(key=lambda r: r.get("avgR", -1e9), reverse=True)
    write_csv(out / "exit_matrix.csv", rows)
    cols = ["variant", "trades", "win%", "netR", "avgR", "avgR_lo95", "avgR_hi95", "PF", "maxDD_R",
            "netR_before_split", "netR_after_split",
            "pos_months", "net_price"]
    width = {c: max(len(c), *(len(str(r.get(c, ""))) for r in rows)) for c in cols}
    print("\n" + "  ".join(c.ljust(width[c]) for c in cols))
    for r in rows:
        print("  ".join(str(r.get(c, "")).ljust(width[c]) for c in cols))
    print(f"\nSELECTION CHECK: best 3 before {a.split}, and what they did afterwards")
    for r in sorted(rows, key=lambda r: r.get("netR_before_split", -1e9), reverse=True)[:3]:
        print(f"  {r['variant']}: before {r.get('netR_before_split')}R -> after {r.get('netR_after_split')}R")
    print(f"\nfill model: {a.fill}\n{check}\nfiles: {out}")


if __name__ == "__main__":
    main()
