"""Measures the KPIs that software can prove and writes docs/kpi-results.json.

    python tests/kpi_report.py

Uses the same live stack as the test suite. Sensor signals are simulated, so
weighing accuracy here is the accuracy of the signal chain, not of a load cell.
"""
import json
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from conftest import ROOT, Stack, until  # noqa: E402

out = {"date": date.today().isoformat()}


def forecast_error(n=90, seed=11):
    """Run-out date error on demand the models have never seen."""
    from app.analytics import forecast
    from app.seed import WEEK, demand

    rng, by, used = np.random.default_rng(seed), {}, {}
    for i in range(n):
        pattern, base = list(WEEK)[i % 3], float(rng.uniform(*[(5, 40), (30, 160), (2, 12)][i % 3]))
        y = [demand(rng, base, pattern, d, d % 7) for d in range(200)]
        past, future = y[:120], np.cumsum(y[120:])
        qty = float(np.mean(y[92:120])) * float(rng.uniform(8, 25))
        actual = int(np.searchsorted(future, qty)) + 1
        r = forecast.run(past, 90, 0)
        exp, early, late = forecast.runout(qty, r.mean, r.sigma)
        err = 100 * abs((exp if exp is not None else 90) - actual) / actual
        by.setdefault(pattern, []).append((err, bool(early is not None and early - 1 <= actual <= (late or 90) + 1)))
        used[r.model] = used.get(r.model, 0) + 1
    rows = [x for v in by.values() for x in v]
    return {"items": n, "mean_error_pct": round(statistics.mean(e for e, _ in rows), 1), "worst_pct": round(max(e for e, _ in rows), 1), "inside_range_pct": round(100 * statistics.mean(k for _, k in rows)),
            "by_pattern": {k: round(statistics.mean(e for e, _ in v), 1) for k, v in by.items()}, "models_chosen": used}


def live():
    from simulator.node import Node
    from websockets.sync.client import connect

    with tempfile.TemporaryDirectory() as d:
        s = Stack(Path(d))
        a = s.login()
        site = a.post("/sites", json={"slug": "kpi", "name": "KPI"}).json()
        a.post("/badges", json={"uid": "A4B23C99", "holder": "K"})
        dev = a.post("/devices", json={"device_id": "KPI-1", "name": "KPI", "site_id": site["id"], "interval_s": 5}).json()
        it = a.post("/items", json={"sku": "K", "name": "K", "unit_weight_g": 65}).json()
        b = a.post("/bins", json={"device_id": dev["id"], "channel": 1, "label": "K", "item_id": it["id"]}).json()
        p = a.post("/provision", json={"device_id": "KPI-1", "claim_code": dev["claim_code"]}).json()
        n = Node("KPI-1", f"stocksense/{p['tenant']}/{p['site']}/KPI-1", p["mqtt"], p["ca_pem"], {1: {"unit_weight_g": 65, "qty": 60}}, 5).start()
        assert n.configured.wait(10)
        until(lambda: a.get(f"/bins/{b['id']}").json()["qty"] == 60, 15)
        lat = []
        with connect(s.url.replace("http", "ws") + "/live") as ws:
            ws.send(a.headers["Authorization"].split()[1])
            for i in range(20):
                t0 = time.monotonic()
                n.move(1, -1 if i % 2 else 1, "A4B23C99")
                while json.loads(ws.recv(10))["kind"] != "movement":
                    pass
                lat.append(time.monotonic() - t0)
                time.sleep(1.2)
        out["event_to_dashboard_s"] = {"n": len(lat), "median": round(statistics.median(lat), 2), "worst": round(max(lat), 2)}
        # 10,000 records collected offline, then sent
        n.set_network(False)
        time.sleep(1)
        have = a.get("/health").json()["messages"]["stored"]
        with n.lock:
            t = int(time.time()) - 400000
            for i in range(10000):
                n.lib.ss_clock(n.core, t + i * 30)
                n.lib.ss_tick(n.core, (n._ms() + (i + 1) * 30000) & 0xFFFFFFFF)
            n.lib.ss_clock(n.core, int(time.time()))
        waiting, sent0 = n.pending(), n.sent
        n.set_network(True)
        until(lambda: n.online, 20)
        t0 = time.monotonic()
        until(lambda: n.pending() == 0, 600, 0.2)
        dt = time.monotonic() - t0
        until(lambda: a.get("/health").json()["messages"]["stored"] - have >= waiting, 120, 0.5)
        h = a.get("/health").json()["messages"]
        out["offline_backlog"] = {"records": waiting, "dropped": n.lib.ss_dropped(n.core), "seconds": round(dt, 1), "per_second": round((n.sent - sent0) / dt), "rejected": h["rejected"]}
        n.stop()
        s.stop_api()
        s.broker.stop()
        s.inbox.smtp.stop()


def firmware():
    t = subprocess.run(["make", "-C", str(ROOT / "firmware"), "test"], capture_output=True, text=True).stdout
    grab = lambda k: next((x.split(k)[1].split()[0] for x in t.splitlines() if k in x), None)
    out["signal_chain_worst_error_pct"] = float(grab("180 points:"))
    out["local_alarm_ms"] = int(grab("alarm after"))
    out["offline_capacity_records"] = int(grab("capacity:"))
    out["firmware_checks"] = next(x for x in t.splitlines() if "checks," in x)


if __name__ == "__main__":
    firmware()
    out["runout_forecast"] = forecast_error()
    live()
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs/kpi-results.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=2))
