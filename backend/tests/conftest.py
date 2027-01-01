"""Starts a real broker (TLS, per-node logins) and a real API process for the whole test run.

Needs PostgreSQL (SS_TEST_DATABASE_URL), the mosquitto package and `make -C firmware lib`.
"""
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from email import message_from_bytes
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "backend")]
DB = os.environ.get("SS_TEST_DATABASE_URL", "postgresql+psycopg://stocksense:stocksense@localhost/stocksense_test")
PASSWORD = "test-password-123"


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_port(p, proc, what):
    for _ in range(150):
        if proc.poll() is not None:
            raise RuntimeError(f"{what} stopped: see its log")
        try:
            socket.create_connection(("127.0.0.1", p), 0.3).close()
            return
        except OSError:
            time.sleep(0.2)
    raise RuntimeError(f"{what} did not start")


class Broker:
    def __init__(self, d: Path):
        self.d, self.port = d, free_port()
        env = {**os.environ, "SS_MQTT_PASSWORD": "broker-password-123"}
        subprocess.run([ROOT / "deploy/make_certs.sh", d / "certs", "localhost", "127.0.0.1"], check=True, capture_output=True)
        subprocess.run([sys.executable, ROOT / "deploy/init_dynsec.py", d / "dynamic-security.json"], check=True, env=env)
        plugin = next(p for p in ("/usr/lib/mosquitto_dynamic_security.so", "/usr/lib/x86_64-linux-gnu/mosquitto_dynamic_security.so") if os.path.exists(p))
        conf = (ROOT / "deploy/mosquitto.conf").read_text().replace("/mosquitto/certs", str(d / "certs")).replace("/mosquitto/data", str(d)).replace("8883", str(self.port)).replace("/usr/lib/mosquitto_dynamic_security.so", plugin)
        (d / "m.conf").write_text(conf + ("\nuser root\n" if os.geteuid() == 0 else ""))
        self.start()

    def start(self):
        self.proc = subprocess.Popen([shutil.which("mosquitto") or "/usr/sbin/mosquitto", "-c", self.d / "m.conf"], stdout=open(self.d / "broker.log", "a"), stderr=subprocess.STDOUT)
        wait_port(self.port, self.proc, "mosquitto")

    def stop(self):
        self.proc.terminate()
        self.proc.wait(10)


class Inbox:
    """Stands in for the mail server and for the SMS and WhatsApp gateways."""

    def __init__(self):
        from aiosmtpd.controller import Controller

        self.mail, self.http, me = [], [], self

        class M:
            async def handle_DATA(self, _s, _session, e):
                me.mail.append((e.rcpt_tos, message_from_bytes(e.content)))
                return "250 OK"

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                me.http.append((self.path, self.rfile.read(int(self.headers["Content-Length"])).decode()))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"{}")

            def log_message(self, *_):
                pass

        self.smtp = Controller(M(), hostname="127.0.0.1", port=free_port())
        self.smtp.start()
        self.web = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.web.serve_forever, daemon=True).start()


class Stack:
    def __init__(self, d: Path):
        import sqlalchemy as sa

        e = sa.create_engine(DB, isolation_level="AUTOCOMMIT")
        with e.connect() as c:
            c.execute(sa.text("DROP SCHEMA public CASCADE"))
            c.execute(sa.text("CREATE SCHEMA public"))
        e.dispose()
        self.d, self.broker, self.inbox, self.port = d, Broker(d), Inbox(), free_port()
        web = f"http://127.0.0.1:{self.inbox.web.server_port}"
        self.env = {**os.environ, "SS_DATABASE_URL": DB, "SS_JWT_SECRET": "t" * 40, "SS_DATA_DIR": str(d / "data"), "SS_PUBLIC_URL": "https://localhost", "SS_MQTT_HOST": "localhost",
                    "SS_MQTT_PORT": str(self.broker.port), "SS_MQTT_PUBLIC_PORT": str(self.broker.port), "SS_MQTT_USERNAME": "backend", "SS_MQTT_PASSWORD": "broker-password-123",
                    "SS_MQTT_CA": str(d / "certs/ca.crt"), "SS_ADMIN_EMAIL": "admin@example.lk", "SS_ADMIN_PASSWORD": PASSWORD, "SS_COMPANY_NAME": "Test Stores", "SS_OFFLINE_AFTER_S": "5",
                    "SS_SMTP_HOST": "127.0.0.1", "SS_SMTP_PORT": str(self.inbox.smtp.port), "SS_SMTP_TLS": "false", "SS_SMS_URL": web + "/sms", "SS_SMS_API_KEY": "k", "SS_SMS_USER_ID": "1",
                    "SS_WHATSAPP_URL": web + "/wa", "SS_WHATSAPP_TOKEN": "t", "SS_WHATSAPP_PHONE_ID": "99"}
        self.start_api()

    def start_api(self):
        self.proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(self.port), "--log-level", "warning"], cwd=ROOT / "backend", env=self.env,
                                     stdout=open(self.d / "api.log", "a"), stderr=subprocess.STDOUT)
        wait_port(self.port, self.proc, "API")
        self.url = f"http://127.0.0.1:{self.port}/api/v1"
        until(lambda: httpx.get(self.url + "/health").json()["broker"], 15)

    def stop_api(self):
        self.proc.terminate()
        self.proc.wait(15)

    def login(self, email="admin@example.lk", password=PASSWORD) -> httpx.Client:
        r = httpx.post(self.url + "/auth/login", json={"email": email, "password": password}).raise_for_status().json()
        return httpx.Client(base_url=self.url, headers={"Authorization": "Bearer " + r["token"]}, timeout=30)


def until(f, timeout=10.0, step=0.05):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        v = f()
        if v:
            return v
        time.sleep(step)
    raise AssertionError(f"still not true after {timeout} s")


@pytest.fixture(scope="session")
def stack(tmp_path_factory):
    s = Stack(tmp_path_factory.mktemp("stack"))
    yield s
    s.stop_api()
    s.broker.stop()
    s.inbox.smtp.stop()


@pytest.fixture(scope="session")
def admin(stack):
    return stack.login()


@pytest.fixture(scope="session")
def site(admin):
    return admin.post("/sites", json={"slug": "kandy", "name": "Kandy store"}).raise_for_status().json()


@pytest.fixture(scope="session")
def badge(admin):
    return admin.post("/badges", json={"uid": "A4B23C99", "holder": "Nimali"}).raise_for_status().json()["uid"]


@pytest.fixture
def make_node(admin, site, badge):
    """Registers, claims and starts a simulated node with one bin of 65 g items."""
    from simulator.node import Node

    made = []

    def make(name, /, qty=30, min_qty=5, bulk=15, unit=65.0, **item):
        d = admin.post("/devices", json={"device_id": name, "name": name.title(), "site_id": site["id"], "interval_s": 5}).raise_for_status().json()
        it = admin.post("/items", json={"name": f"Item {name}", **item, "sku": f"SKU-{name}", "unit_weight_g": unit, "unit_price": 100}).raise_for_status().json()
        b = admin.post("/bins", json={"device_id": d["id"], "channel": 1, "label": f"Bin {name}", "item_id": it["id"], "min_qty": min_qty, "bulk_qty": bulk, "full_qty": 60}).raise_for_status().json()
        p = admin.post("/provision", json={"device_id": name, "claim_code": d["claim_code"]}).raise_for_status().json()
        n = Node(name, f"stocksense/{p['tenant']}/{p['site']}/{name}", p["mqtt"], p["ca_pem"], {1: {"unit_weight_g": unit, "qty": qty, "min_qty": min_qty, "bulk_qty": bulk}}, 5).start()
        made.append(n)
        n.bin, n.dev, n.prov, n.item = b["id"], d["id"], p, it["id"]
        assert n.configured.wait(10)
        until(lambda: admin.get(f"/bins/{n.bin}").json()["qty"] == qty, 15)
        return n

    yield make
    for n in made:
        n.stop()
