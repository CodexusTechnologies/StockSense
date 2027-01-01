"""Runs the demonstration nodes against a StockSense server.

    python -m simulator --api https://localhost:8443 --email admin@demo.lk --password ... [--ca deploy/certs/ca.crt]

Each node signs up the way a real one does: an administrator issues a claim
code, the node trades it for its own broker login. After that, staff take and
add stock at random. --control opens a small local port to trigger events:

    curl -X POST 'localhost:9100/move?node=SS-DEMO-01&ch=1&units=-5'          (no card)
    curl -X POST 'localhost:9100/move?node=SS-DEMO-01&ch=1&units=-5&badge=A4B23C99'
    curl -X POST 'localhost:9100/mains?node=SS-DEMO-01&up=0'
    curl -X POST 'localhost:9100/network?node=SS-DEMO-01&up=0'
    curl -X POST 'localhost:9100/climate?node=SS-DEMO-05&temp=34&hum=72'
"""
import argparse
import os
import random
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qsl, urlparse

import httpx

from .node import Node


def enrol(api: httpx.Client, device: dict) -> dict:
    code = api.post(f"/devices/{device['id']}/claim").raise_for_status().json()["claim_code"]
    return api.post("/provision", json={"device_id": device["device_id"], "claim_code": code, "firmware_version": "1.0.0"}).raise_for_status().json()


def launch(api: httpx.Client, prefix="SS-DEMO", broker: str | None = None) -> dict[str, Node]:
    bins = api.get("/overview").raise_for_status().json()["bins"]
    nodes = {}
    for d in api.get("/devices").raise_for_status().json():
        if not d["device_id"].startswith(prefix):
            continue
        p = enrol(api, d)
        if broker:  # inside Docker the broker has another name than the one nodes outside use
            p["mqtt"]["host"] = broker
        mine = {b["channel"]: {"capacity_g": b["capacity_g"], "unit_weight_g": b["item"]["unit_weight_g"] if b["item"] else 0, "qty": b["qty"] or 0, "min_qty": b["min_qty"], "bulk_qty": b["bulk_qty"]}
                for b in bins if b["device_id"] == d["id"]}
        n = Node(d["device_id"], f"stocksense/{p['tenant']}/{p['site']}/{d['device_id']}", p["mqtt"], p["ca_pem"], mine, d["interval_s"])
        if d["temperature_c"] is not None:
            n.temp, n.hum = min(d["temperature_c"], d["temp_max_c"] - 2), min(d["humidity_pct"], d["hum_max_pct"] - 5)
        nodes[d["device_id"]] = n.start()
    return nodes


def life(nodes, badges, every):
    """Ordinary working day, faster than real life."""
    while True:
        time.sleep(random.expovariate(1 / every))
        n = random.choice(list(nodes.values()))
        ch = random.choice(list(n.cells))
        q, cfg = n.qty(ch), n.cfg["channels"][ch]
        if q <= cfg[2]:
            n.move(ch, cfg[2] * 3, random.choice(badges))
        else:
            n.move(ch, -max(1, min(q, int(random.expovariate(1 / max(1, cfg[3] / 12))) + 1)), random.choice(badges) if random.random() > 0.02 else None)


def control(nodes, port):
    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            u = urlparse(self.path)
            q = dict(parse_qsl(u.query))
            try:
                n = nodes[q["node"]]
                if u.path == "/move":
                    n.move(int(q["ch"]), int(q["units"]), q.get("badge"))
                elif u.path == "/mains":
                    n.set_mains(q["up"] == "1")
                elif u.path == "/network":
                    n.set_network(q["up"] == "1")
                elif u.path == "/climate":
                    n.temp, n.hum = float(q.get("temp", n.temp)), float(q.get("hum", n.hum))
                else:
                    raise KeyError(u.path)
                code = 204
            except (KeyError, ValueError):
                code = 400
            self.send_response(code)
            self.end_headers()

        def log_message(self, *_):
            pass

    threading.Thread(target=HTTPServer(("127.0.0.1", port), H).serve_forever, daemon=True).start()


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--api", default=os.environ.get("SS_API", "https://localhost:8443"))
    a.add_argument("--email", default="admin@demo.lk")
    a.add_argument("--password", default=os.environ.get("SS_DEMO_PASSWORD"), required="SS_DEMO_PASSWORD" not in os.environ)
    a.add_argument("--ca", default=os.environ.get("SS_CA"))
    a.add_argument("--every", type=float, default=12, help="average seconds between random movements, 0 = none")
    a.add_argument("--broker", default=os.environ.get("SS_SIM_BROKER"), help="use this broker host instead of the one the server names")
    a.add_argument("--control", type=int, default=0, help="local control port")
    x = a.parse_args()
    api = httpx.Client(base_url=x.api.rstrip("/") + "/api/v1", verify=x.ca or True, timeout=30)
    for _ in range(60):
        try:
            r = api.post("/auth/login", json={"email": x.email, "password": x.password})
            break
        except httpx.TransportError:
            time.sleep(2)
    r.raise_for_status()
    api.headers["Authorization"] = f"Bearer {r.json()['token']}"
    badges = [b["uid"] for b in api.get("/badges").json() if b["active"]]
    nodes = launch(api, broker=x.broker)
    print(f"{len(nodes)} simulated nodes running", flush=True)
    if x.control:
        control(nodes, x.control)
    if x.every:
        time.sleep(8)
        life(nodes, badges, x.every)
    threading.Event().wait()


if __name__ == "__main__":
    main()
