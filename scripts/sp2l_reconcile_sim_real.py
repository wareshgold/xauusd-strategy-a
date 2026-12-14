"""Match simulated trades with real MT5 trades. READ-ONLY towards MT5.

Run after sp2l_exit_matrix_tick.py. All amounts are USD per 0.01 lot.
"""
from __future__ import annotations

import argparse, calendar, csv, time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def epoch(s):  # broker/server clock written as if UTC, same basis as MT5 deal.time
    return calendar.timegm(time.strptime(s, "%Y-%m-%d %H:%M:%S"))


def real_trades(mt5, magic, since, until):
    deals = mt5.history_deals_get(since, until)
    if deals is None:
        raise SystemExit(f"history_deals_get failed: {mt5.last_error()}")
    pos = {}
    for d in deals:
        pos.setdefault(d.position_id, []).append(d)
    out = []
    for ds in pos.values():
        opens = [d for d in ds if d.entry == 0 and d.magic == magic]
        closes = [d for d in ds if d.entry == 1]
        if not opens or not closes:
            continue
        o, c = opens[0], closes[-1]
        out.append({"t": o.time, "dir": "BUY" if o.type == 0 else "SELL", "fill": o.price, "exit": c.price,
                    "net": sum(d.profit + d.commission + d.swap for d in ds) * 0.01 / o.volume})
    return sorted(out, key=lambda x: x["t"])


def match(sim, real, tol):
    pairs = sorted((abs(s["t"] - r["t"]), i, j) for i, s in enumerate(sim) for j, r in enumerate(real)
                   if s["dir"] == r["dir"] and abs(s["t"] - r["t"]) <= tol)
    used_s, used_r, out = set(), set(), []
    for _, i, j in pairs:
        if i not in used_s and j not in used_r:
            used_s.add(i); used_r.add(j); out.append((sim[i], real[j]))
    return (out, [s for i, s in enumerate(sim) if i not in used_s],
            [r for j, r in enumerate(real) if j not in used_r])


def total(rows):
    return f"{len(rows):5d} trades  wins {sum(r['net'] > 0 for r in rows):5d}  net {sum(r['net'] for r in rows):9.2f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", default=str(HERE.parent / "artifacts" / "exit_matrix_tick" / "current_trades.csv"))
    ap.add_argument("--since", default="2026-11-01 00:00:00")
    ap.add_argument("--magic", type=int, default=26092301)
    ap.add_argument("--tolerance", type=int, default=90, help="seconds between fill times")
    a = ap.parse_args()
    since = epoch(a.since)
    with open(a.sim, newline="", encoding="utf-8") as f:
        sim = [{"t": epoch(r["fill_time"]), "dir": r["direction"], "fill": float(r["fill"]),
                "net": float(r["pnl_price"]),
                "exit": float(r["fill"]) + (1 if r["direction"] == "BUY" else -1) * float(r["pnl_price"])}
               for r in csv.DictReader(f) if epoch(r["fill_time"]) >= since]
    import MetaTrader5 as mt5
    if not mt5.initialize():
        raise SystemExit(f"MT5 initialize failed: {mt5.last_error()}")
    try:
        real = real_trades(mt5, a.magic, since, int(time.time()) + 86400)
    finally:
        mt5.shutdown()
    pairs, only_sim, only_real = match(sim, real, a.tolerance)
    print("sim  all      ", total(sim))
    print("real all      ", total(real))
    print("sim  matched  ", total([p[0] for p in pairs]))
    print("real matched  ", total([p[1] for p in pairs]))
    print("sim  only     ", total(only_sim))
    print("real only     ", total(only_real))
    if pairs:
        sign = [1 if s["dir"] == "BUY" else -1 for s, _ in pairs]
        n = len(pairs)
        # positive = real was better than the simulator
        print(f"avg entry advantage of real: {sum(g * (s['fill'] - r['fill']) for g, (s, r) in zip(sign, pairs)) / n:+.3f}")
        print(f"avg net advantage of real:   {sum(r['net'] - s['net'] for s, r in pairs) / n:+.3f}")
        print(f"same outcome (win/loss):     {100 * sum((s['net'] > 0) == (r['net'] > 0) for s, r in pairs) / n:.1f}%")


if __name__ == "__main__":
    main()
