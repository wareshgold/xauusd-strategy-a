import json, os, subprocess, time
from pathlib import Path
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
EVENTS = ROOT / "artifacts" / "forward-test" / "SP2L_V3_1_XAUUSD_RR4_ACT40_FORWARD_EVENTS.jsonl"
STATE = ROOT / "runtime" / "sp2l_v3_1_xauusd_rr4_act40_forward_state.json"
TRAIL = ROOT / "runtime" / "sp2l_v3_1_xauusd_rr4_act40_trailing_state.json"
LOG_DIR = ROOT / "artifacts" / "forward-test" / "restart-logs"
RUNNER_NAME = "run_sp2l_v3_1_xauusd_forward_test.py"
PORT = 8790

PAGE = r"""<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SP2L V3.1 Read-only Observer</title>
<style>
body{font:14px Segoe UI,Arial;background:#101722;color:#e8edf5;margin:22px}
h1{font-size:22px}h2{font-size:16px;margin:0 0 12px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px}
.card{background:#1b2736;border:1px solid #344357;border-radius:9px;padding:14px;min-width:0}
.big{font-size:22px;font-weight:650}.muted{color:#9eafc3}.ok{color:#75d69a}.bad{color:#ff8585}
pre{white-space:pre-wrap;overflow-wrap:anywhere;max-height:340px;overflow:auto;background:#111b28;padding:10px;border-radius:6px}
table{width:100%;border-collapse:collapse}td{padding:5px;border-bottom:1px solid #344357;vertical-align:top}
td:first-child{color:#aebdd0;width:42%}
#events{max-height:420px}.top{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap}
</style></head><body>
<div class="top"><div><h1>SP2L V3.1 â€” Read-only Observer</h1>
<div class="muted">Local only Â· Read-only Â· Refresh every 3 seconds Â· No MT5 connection</div></div>
<div id="updated" class="muted">Loadingâ€¦</div></div>
<div class="grid" style="margin-top:16px">
<section class="card"><h2>Runner Processes</h2><div id="proc" class="big">â€”</div><pre id="processes"></pre></section>
<section class="card"><h2>Polling Activity (State Write Age)</h2><div id="poll" class="big">â€”</div><div id="stateinfo" class="muted"></div><div id="eventinfo" class="muted"></div></section>
<section class="card"><h2>State Snapshot</h2><div id="counts"></div></section>
<section class="card"><h2>Error / Warning Monitor</h2><div id="errors"></div></section>
<section class="card"><h2>Log Files</h2><div id="logs"></div></section>
<section class="card"><h2>Trailing State</h2><pre id="trail"></pre></section>
<section class="card" style="grid-column:1/-1"><h2>Recent Event Stream</h2><pre id="events"></pre></section>
</div>
<script>
const el=id=>document.getElementById(id);
function age(v){if(v===null||v===undefined)return "Not available";return v<60?Math.round(v)+"s":Math.floor(v/60)+"m "+Math.round(v%60)+"s";}
async function refresh(){
 try{
  const r=await fetch('/api',{cache:'no-store'});const d=await r.json();
  el('updated').textContent='Dashboard refresh: '+new Date().toLocaleTimeString();
  el('proc').textContent=d.processes.length+' matching process(es)';
  el('proc').className='big '+(d.processes.length?'ok':'bad');
  el('processes').textContent=JSON.stringify(d.processes,null,2);
  el('poll').textContent=age(d.state.age_seconds);
  el('poll').className='big '+(d.state.age_seconds!==null&&d.state.age_seconds<30?'ok':'bad');
   el('stateinfo').textContent='State file write time: '+(d.state.mtime||'Not found')+' ? State age is a polling-activity proxy, not a dedicated heartbeat.';
   el('eventinfo').textContent='Latest event age: '+age(d.event_stats.latest_event_age_seconds)+' ? Latest event UTC: '+(d.event_stats.latest_event_utc||'Not available')+' ? Events since latest START (read window): '+(d.event_stats.count_since_latest_start===null?'Not available':d.event_stats.count_since_latest_start);
  el('counts').textContent=JSON.stringify(d.state.counts,null,2);
el('errors').textContent='SINCE LATEST START\nTechnical errors: '+(d.event_stats.errors_since_latest_start===null?'Not available':d.event_stats.errors_since_latest_start)+'\nWarnings: '+(d.event_stats.warnings_since_latest_start===null?'Not available':d.event_stats.warnings_since_latest_start)+'\nExecution blocked: '+(d.event_stats.blocked_since_latest_start===null?'Not available':d.event_stats.blocked_since_latest_start)+'\n\nHISTORICAL TOTALS (LAST 250 EVENTS)\nTechnical errors: '+d.error_events.length+'\nWarnings: '+d.warning_events.length+'\nExecution blocked: '+d.blocked_events.length+'\n\nLATEST TECHNICAL ERRORS\n'+JSON.stringify(d.error_events.slice(-12).reverse(),null,2)+'\n\nLATEST BLOCKED EVENTS\n'+JSON.stringify(d.blocked_events.slice(-12).reverse(),null,2);
  el('logs').textContent=JSON.stringify(d.logs,null,2);
  el('trail').textContent=JSON.stringify(d.trailing_state,null,2);
  el('events').textContent=d.events.slice(-30).reverse().map(x=>JSON.stringify(x)).join('\n')||'No events read';
 }catch(e){el('updated').textContent='Observer API error: '+e;}
}
refresh();setInterval(refresh,3000);
</script></body></html>"""

def file_info(path):
    try:
        st = path.stat()
        return {"path": str(path), "exists": True,
                "bytes": st.st_size,
                "mtime": datetime.fromtimestamp(st.st_mtime).astimezone().isoformat(timespec="seconds"),
                "age_seconds": max(0, time.time()-st.st_mtime)}
    except Exception as e:
        return {"path": str(path), "exists": False, "error": str(e), "age_seconds": None}

def tail_lines(path, max_bytes=512*1024, max_lines=250):
    try:
        with path.open("rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size-max_bytes))
            raw = f.read().decode("utf-8", errors="replace")
        return raw.splitlines()[-max_lines:]
    except Exception:
        return []

def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        return {"read_error": str(e)}

def get_processes():
    ps = r"""
    $p = Get-CimInstance Win32_Process | Where-Object {
      $_.Name -eq 'python.exe' -and $_.CommandLine -and $_.CommandLine.Contains('run_sp2l_v3_1_xauusd_forward_test.py')
    } | Select-Object ProcessId,ParentProcessId,Name,CreationDate,ExecutablePath,CommandLine
    if ($p) { ConvertTo-Json -InputObject @($p) -Depth 3 -Compress } else { '[]' }
    """
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive",
             "-ExecutionPolicy", "Bypass", "-Command", ps],
            capture_output=True, text=True, timeout=8
        )
        if result.returncode != 0:
            return [{"query_error": result.stderr.strip() or "PowerShell process query failed"}]
        data = json.loads(result.stdout.strip() or "[]")
        return data if isinstance(data, list) else [data]
    except Exception as e:
        return [{"query_error": str(e)}]

def parse_event_time(row):
    value = row.get("ts_utc") if isinstance(row, dict) else None
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None

def snapshot():
    event_rows = []
    for line in tail_lines(EVENTS):
        try:
            event_rows.append(json.loads(line))
        except Exception:
            event_rows.append({"parse_error": line[:500]})

    errors, warnings, blocked = [], [], []
    for row in event_rows:
        name = str(row.get("event", row.get("type", ""))).upper()
        if "BLOCKED" in name:
            blocked.append(row)
        elif any(k in name for k in ("ERROR", "FAILED", "FAILURE", "EXCEPTION", "TRACEBACK")):
            errors.append(row)
        elif any(k in name for k in ("WARN", "DEFERRED", "SKIPPED")):
            warnings.append(row)

    now_utc = datetime.now(timezone.utc)
    timed_events = [
        (i, parse_event_time(row))
        for i, row in enumerate(event_rows)
    ]
    valid_times = [(i, t) for i, t in timed_events if t is not None]
    latest_event_time = max((t for _, t in valid_times), default=None)

    start_indices = [
        i for i, row in enumerate(event_rows)
        if str(row.get("event", row.get("type", ""))).upper() == "START"
    ]
    latest_start_index = start_indices[-1] if start_indices else None
    latest_start_time = (
        parse_event_time(event_rows[latest_start_index])
        if latest_start_index is not None else None
    )

    since_start_rows = (
        event_rows[latest_start_index:]
        if latest_start_index is not None else []
    )
    since_start_errors, since_start_warnings, since_start_blocked = [], [], []
    for row in since_start_rows:
        name = str(row.get("event", row.get("type", ""))).upper()
        if "BLOCKED" in name:
            since_start_blocked.append(row)
        elif any(k in name for k in ("ERROR", "FAILED", "FAILURE", "EXCEPTION", "TRACEBACK")):
            since_start_errors.append(row)
        elif any(k in name for k in ("WARN", "DEFERRED", "SKIPPED")):
            since_start_warnings.append(row)

    event_stats = {
        "read_window_limit": 250,
        "count_in_read_window": len(event_rows),
        "latest_start_found": latest_start_index is not None,
        "latest_start_utc": latest_start_time.isoformat() if latest_start_time else None,
        "count_since_latest_start": (
            len(event_rows) - latest_start_index
            if latest_start_index is not None else None
        ),
        "errors_since_latest_start": len(since_start_errors) if latest_start_index is not None else None,
        "warnings_since_latest_start": len(since_start_warnings) if latest_start_index is not None else None,
        "blocked_since_latest_start": len(since_start_blocked) if latest_start_index is not None else None,
        "latest_event_utc": latest_event_time.isoformat() if latest_event_time else None,
        "latest_event_age_seconds": (
            max(0, (now_utc - latest_event_time).total_seconds())
            if latest_event_time else None
        )
    }

    state_info = file_info(STATE)
    state_data = read_json(STATE) if state_info["exists"] else {}
    if isinstance(state_data, dict):
        counts = {}
        for key in ("seen","notified","deals","deal_events","orders","positions",
                    "position_orders","order_states","pending_signal_notifications","signal_orders"):
            value = state_data.get(key, [])
            counts[key] = len(value) if isinstance(value, (list, dict)) else None
    else:
        counts = {"state_format": "unexpected"}

    trail_info = file_info(TRAIL)
    trail_data = read_json(TRAIL) if trail_info["exists"] else {"status":"not found"}

    logs = []
    if LOG_DIR.exists():
        for p in sorted(LOG_DIR.glob("runner_*.log"), key=lambda x:x.stat().st_mtime, reverse=True)[:3]:
            info = file_info(p)
            info["tail"] = tail_lines(p, 32*1024, 25)
            logs.append(info)
        for p in sorted(LOG_DIR.glob("runner_*.err"), key=lambda x:x.stat().st_mtime, reverse=True)[:3]:
            info = file_info(p)
            info["tail"] = tail_lines(p, 32*1024, 25)
            logs.append(info)

    return {
        "observer_time": datetime.now(timezone.utc).isoformat(),
        "processes": get_processes(),
        "state": {**state_info, "counts": counts},
        "trailing_state": {"file": trail_info, "content": trail_data},
        "events": event_rows[-100:],
        "error_events": errors[-100:],
        "warning_events": warnings[-100:],
        "blocked_events": blocked[-100:],
        "event_stats": event_stats,
        "logs": logs
    }

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            body = PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type","text/html; charset=utf-8")
        elif path == "/api":
            body = json.dumps(snapshot(), ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type","application/json; charset=utf-8")
        else:
            body = b"Not found"
            self.send_response(404)
            self.send_header("Content-Type","text/plain; charset=utf-8")
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        print("[OBSERVER] " + (fmt % args), flush=True)

if __name__ == "__main__":
    print("SP2L V3.1 READ-ONLY OBSERVER", flush=True)
    print("ROOT=" + str(ROOT), flush=True)
    print("EVENTS=" + str(EVENTS), flush=True)
    print("STATE=" + str(STATE), flush=True)
    print("BIND=127.0.0.1:" + str(PORT), flush=True)
    print("READ_ONLY=True | MT5_CONNECTION=False | ORDER_ACTIONS=False", flush=True)
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("OBSERVER_STOPPED_BY_USER", flush=True)
    finally:
        server.server_close()
