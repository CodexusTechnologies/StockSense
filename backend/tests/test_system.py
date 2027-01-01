"""End-to-end tests: real firmware core -> TLS broker -> API -> database."""
import json
import ssl
import time

import httpx
import pytest
from conftest import PASSWORD, until

METRICS = {}


def alerts(admin, bin_id=None, type_=None, status="open"):
    return [a for a in admin.get("/alerts", params={"status": status}).json() if bin_id in (None, a["bin_id"]) and type_ in (None, a["type"])]


def moves(admin, n):
    return admin.get("/movements", params={"bin_id": n.bin}).json()["rows"]


def test_health(stack):
    h = httpx.get(stack.url + "/health").json()
    assert h["ok"] and h["database"] and h["broker"]


def test_authorised_and_unauthorised_removal(admin, make_node, badge):
    n = make_node("REMOVE-1")
    n.move(1, -4, badge)
    m = until(lambda: moves(admin, n))[0]
    assert (m["delta_qty"], m["qty_after"], m["holder"], m["authorised"]) == (-4, 26, "Nimali", True)
    with n.lock:
        n.lib.ss_badges(n.core, b"", 0)
    time.sleep(0.1)
    n.lib.ss_node(n.core, 5, 35, 75, -1, -1)
    # a fresh node has no active card window
    n2 = make_node("REMOVE-2")
    t0 = time.monotonic()
    n2.move(1, -20)
    a = until(lambda: alerts(admin, n2.bin, "ANOMALY_UNAUTHENTICATED_REMOVAL"))[0]
    METRICS["event to API"] = time.monotonic() - t0
    assert a["severity"] == "HIGH" and "20 x Item REMOVE-2" in a["text"]
    b = admin.get(f"/bins/{n2.bin}").json()
    assert b["qty"] == 10 and b["book_qty"] == 30  # the record still expects the missing 20
    assert admin.post(f"/alerts/{a['id']}/resolve", json={"resolution": "loss", "note": "camera checked"}).json()["status"] == "resolved"
    assert admin.get(f"/bins/{n2.bin}").json()["book_qty"] == 10
    r = next(x for x in admin.get("/reports/stock").json()["rows"] if x["bin_id"] == n2.bin)
    assert r["lost"] == 20 and r["loss_value"] == 2000
    assert admin.post(f"/alerts/{a['id']}/resolve", json={"resolution": "fixed"}).status_code == 409


def test_low_and_out_of_stock_open_and_close(admin, make_node, badge):
    n = make_node("LOW-1", qty=10, bulk=0)
    n.move(1, -6, badge)
    until(lambda: alerts(admin, n.bin, "STOCK_LOW"))
    n.move(1, -4, badge)
    until(lambda: alerts(admin, n.bin, "STOCK_OUT"))
    n.move(1, 40, badge)
    until(lambda: not alerts(admin, n.bin))
    assert {a["resolution"] for a in alerts(admin, n.bin, status="resolved")} == {"auto"}


def test_bulk_removal(admin, make_node, badge):
    n = make_node("BULK-1")
    n.move(1, -16, badge)
    until(lambda: alerts(admin, n.bin, "ANOMALY_BULK_REMOVAL"))


def test_network_outage_loses_nothing(admin, make_node, badge):
    n = make_node("OUTAGE-1", qty=50, bulk=0)
    n.set_network(False)
    for _ in range(6):
        n.move(1, -2, badge)
        time.sleep(1.2)
    waiting = n.pending()
    assert waiting >= 12 and admin.get(f"/bins/{n.bin}").json()["qty"] == 50
    n.set_network(True)
    until(lambda: admin.get(f"/bins/{n.bin}").json()["qty"] == 38, 15)
    until(lambda: n.pending() == 0)
    assert [m["delta_qty"] for m in moves(admin, n)] == [-2] * 6
    assert n.lib.ss_dropped(n.core) == 0


def test_server_restart_loses_nothing(stack, admin, make_node, badge):
    n = make_node("RESTART-1", qty=50, bulk=0)
    stack.stop_api()
    try:
        n.move(1, -3, badge)
        time.sleep(1.5)
        n.move(1, -3, badge)
        time.sleep(1.5)
    finally:
        stack.start_api()
    until(lambda: admin.get(f"/bins/{n.bin}").json()["qty"] == 44, 15)
    assert [m["delta_qty"] for m in moves(admin, n)] == [-3, -3]


def test_broker_restart_recovers(stack, admin, make_node, badge):
    n = make_node("BROKER-1", qty=50, bulk=0)
    stack.broker.stop()
    n.move(1, -5, badge)
    time.sleep(2)
    stack.broker.start()
    until(lambda: admin.get(f"/bins/{n.bin}").json()["qty"] == 45, 30)
    assert len(moves(admin, n)) == 1


def test_power_cut_and_climate(admin, make_node):
    n = make_node("POWER-1")
    n.set_mains(False)
    a = until(lambda: [x for x in alerts(admin, None, "POWER_OUTAGE") if x["node"] == "Power-1"])
    assert "battery" in a[0]["text"]
    n.set_mains(True)
    until(lambda: not [x for x in alerts(admin, None, "POWER_OUTAGE") if x["node"] == "Power-1"])
    n.temp = 39
    until(lambda: [x for x in alerts(admin, None, "OVER_TEMPERATURE") if x["node"] == "Power-1"])
    n.temp = 27
    until(lambda: not [x for x in alerts(admin, None, "OVER_TEMPERATURE") if x["node"] == "Power-1"])


def test_sensor_fault(admin, make_node):
    n = make_node("FAULT-1")
    n.cells[1].broken = True
    until(lambda: alerts(admin, n.bin, "SENSOR_FAULT"))
    until(lambda: admin.get(f"/bins/{n.bin}").json()["level"] == "fault")
    n.cells[1].broken = False
    until(lambda: not alerts(admin, n.bin, "SENSOR_FAULT"))
    assert admin.get(f"/bins/{n.bin}").json()["qty"] == 30


def test_node_goes_silent(admin, make_node):
    n = make_node("SILENT-1")
    n.set_network(False)
    until(lambda: [x for x in alerts(admin, None, "DEVICE_OFFLINE") if x["node"] == "Silent-1"], 45)


def test_tare_and_calibrate_from_the_dashboard(admin, make_node):
    n = make_node("SCALE-1")
    n.cells[1].grams = 320
    time.sleep(3)
    c = admin.post(f"/devices/{n.dev}/command", json={"action": "TARE_SCALE", "channel": 1}).json()
    done = lambda: next(x for x in admin.get(f"/devices/{n.dev}/commands").json() if x["id"] == c["id"])["status"]
    until(lambda: done() == "ok")
    time.sleep(2)
    n.cells[1].grams = 2320
    time.sleep(3)
    c = admin.post(f"/devices/{n.dev}/command", json={"action": "CALIBRATE", "channel": 1, "known_reference_weight_g": 2000}).json()
    until(lambda: done() == "ok")
    time.sleep(3)
    assert abs(n.lib.ss_weight(n.core, 0) - 2000) < 5


def test_duplicate_and_hostile_messages(stack, admin, make_node):
    import paho.mqtt.client as paho

    n = make_node("DUP-1")
    n.stop_flag.set()
    msg = {"schema": 2, "device_id": "DUP-1", "firmware_version": "1.0.0", "seq": 4_000_000_000, "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event_type": "STOCK_REMOVED", "channel": 1,
           "data": {"quantity_delta": -1, "quantity_after": 29, "delta_weight_g": -65, "weight_after_g": 1885, "rfid_uid": "A4B23C99"}, "environment": {}, "power": {}}
    for _ in range(3):
        n.client.publish(n.base + "/events", json.dumps(msg), 1)
    for bad in ("not json", "[]", "{}", '{"seq": "x"}', '{"seq": 1, "timestamp": "yesterday"}', json.dumps({**msg, "seq": 5, "data": {"quantity_delta": "many"}})):
        n.client.publish(n.base + "/events", bad, 1)
    until(lambda: moves(admin, n))
    time.sleep(1)
    assert len(moves(admin, n)) == 1
    assert httpx.get(stack.url + "/health").json()["ok"]

    # A node may only use its own topics, and nobody gets in without a login
    got = []
    spy = paho.Client(paho.CallbackAPIVersion.VERSION2, client_id="DUP-1")
    spy.username_pw_set(n.prov["mqtt"]["username"], n.prov["mqtt"]["password"])
    spy.tls_set_context(ssl.create_default_context(cadata=n.prov["ca_pem"]))
    spy.on_message = lambda *a: got.append(a)
    spy.connect("localhost", stack.broker.port)
    spy.loop_start()
    spy.subscribe("stocksense/#", 1)
    spy.publish(n.base.replace("DUP-1", "REMOVE-1") + "/events", json.dumps({**msg, "seq": 4_000_000_001}), 1)
    time.sleep(1.5)
    spy.loop_stop()
    assert not [m for _, _, m in got if "REMOVE-1" in m.topic]
    codes = []
    anon = paho.Client(paho.CallbackAPIVersion.VERSION2)
    anon.tls_set_context(ssl.create_default_context(cadata=n.prov["ca_pem"]))
    anon.on_connect = lambda c, u, f, rc, p: codes.append(rc.is_failure)
    anon.connect("localhost", stack.broker.port)
    anon.loop_start()
    until(lambda: codes)
    anon.loop_stop()
    assert codes[0]


def test_claim_code_works_once(admin, site):
    d = admin.post("/devices", json={"device_id": "CLAIM-1", "name": "Claim", "site_id": site["id"]}).json()
    bad = admin.post("/provision", json={"device_id": "CLAIM-1", "claim_code": "AAAA-BBBB-CCCC"})
    good = admin.post("/provision", json={"device_id": "CLAIM-1", "claim_code": d["claim_code"].lower()})
    again = admin.post("/provision", json={"device_id": "CLAIM-1", "claim_code": d["claim_code"]})
    assert (bad.status_code, good.status_code, again.status_code) == (403, 200, 403)
    assert "BEGIN PUBLIC KEY" in good.json()["ota_public_key"]


def test_roles_and_tenants(stack, admin, make_node):
    n = make_node("ROLE-1")
    assert admin.post("/users", json={"email": "v@example.lk", "name": "V", "role": "viewer", "password": PASSWORD}).status_code == 201
    v = stack.login("v@example.lk")
    assert v.get("/overview").status_code == 200
    for m, p, j in (("POST", "/items", {"sku": "X", "name": "X", "unit_weight_g": 1}), ("POST", f"/devices/{n.dev}/command", {"action": "REBOOT"}), ("GET", "/users", None), ("GET", "/badges", None),
                    ("POST", "/orders", {"bin_id": n.bin, "qty": 1}), ("DELETE", f"/bins/{n.bin}", None), ("GET", "/audit", None)):
        assert v.request(m, p, json=j).status_code == 403, p
    assert httpx.get(stack.url + "/overview").status_code == 401
    assert httpx.get(stack.url + "/overview", headers={"Authorization": "Bearer x.y.z"}).status_code == 401
    # a second company sees nothing of the first
    import sqlalchemy as sa
    from conftest import DB

    e = sa.create_engine(DB)
    with e.begin() as c:
        t = c.execute(sa.text("INSERT INTO tenants (slug,name,currency) VALUES ('other','Other','LKR') RETURNING id")).scalar()
        c.execute(sa.text("INSERT INTO users (tenant_id,email,name,role,password_hash,language,phone,notify_email,notify_sms,notify_whatsapp,notify_min,active,token_version) "
                          "SELECT :t,'o@example.lk','O','admin',password_hash,'en','',false,false,false,'HIGH',true,0 FROM users WHERE email='admin@example.lk'"), {"t": t})
    o = stack.login("o@example.lk")
    assert o.get("/overview").json()["bins"] == [] and o.get("/alerts").json() == [] and o.get("/movements").json()["rows"] == []
    for p in (f"/bins/{n.bin}", f"/devices/{n.dev}/commands"):
        assert o.get(p).status_code == 404
    assert o.put(f"/items/{n.item}", json={"sku": "X", "name": "X", "unit_weight_g": 1}).status_code == 404
    # signing out everywhere after a password change
    assert v.patch("/me", json={"current_password": PASSWORD, "new_password": "another-password-1"}).status_code == 200
    assert v.get("/me").status_code == 401


def test_sign_in_limit(stack):
    codes = [httpx.post(stack.url + "/auth/login", json={"email": "nobody@example.lk", "password": "x"}).status_code for _ in range(10)]
    assert codes[0] == 401 and codes[-1] == 429


def test_notifications_in_three_languages(stack, admin, make_node, badge):
    for lang, mail in (("si", "si@example.lk"), ("ta", "ta@example.lk")):
        admin.post("/users", json={"email": mail, "name": lang, "role": "manager", "password": PASSWORD}).raise_for_status()
        stack.login(mail).patch("/me", json={"language": lang, "phone": "+94771234567", "notify_email": True, "notify_sms": lang == "si", "notify_whatsapp": lang == "ta"}).raise_for_status()
    n = make_node("NOTIFY-1", name_si="බොත්තම්", name_ta="பொத்தான்கள்")
    n.move(1, -6)
    mails = until(lambda: {m[0][0]: m[1]["Subject"] for m in stack.inbox.mail if "NOTIFY" in str(m[1].get_payload(decode=True).decode())} if len(stack.inbox.mail) >= 2 else None)
    from email.header import decode_header

    text = lambda s: "".join(p.decode(c or "ascii") if isinstance(p, bytes) else p for p, c in decode_header(s))
    assert "බොත්තම්" in text(mails["si@example.lk"]) and "பொத்தான்கள்" in text(mails["ta@example.lk"])
    until(lambda: {p for p, _ in stack.inbox.http} == {"/sms", "/wa/99/messages"})


def test_live_updates(stack, admin, make_node, badge):
    from websockets.sync.client import connect

    n = make_node("LIVE-1")
    with connect(stack.url.replace("http", "ws") + "/live") as ws:
        ws.send(admin.headers["Authorization"].split()[1])
        assert json.loads(ws.recv(5))["kind"] == "ready"
        t0 = time.monotonic()
        n.move(1, -2, badge)
        while True:
            m = json.loads(ws.recv(10))
            if m["kind"] == "movement" and m["bin_id"] == n.bin:
                break
        METRICS["event to dashboard"] = time.monotonic() - t0
        assert m["qty"] == 28
    print("\n", METRICS)
    assert METRICS["event to dashboard"] < 5
    with connect(stack.url.replace("http", "ws") + "/live") as ws:
        ws.send("wrong")
        with pytest.raises(Exception):  # noqa: B017
            ws.recv(5)
            ws.recv(5)


def test_signed_firmware(admin, make_node):
    import base64
    import hashlib

    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    n = make_node("OTA-1")
    img = b"\xe9" + bytes(range(256)) * 20
    f = admin.post("/firmware", data={"version": "1.0.1"}, files={"image": ("a.bin", img)}).raise_for_status().json()
    assert f["sha256"] == hashlib.sha256(img).hexdigest()
    assert admin.post("/firmware", data={"version": "1.0.1"}, files={"image": ("a.bin", b"MZ" + img)}).status_code == 422
    got = []
    orig = n.client.on_message
    n.client.on_message = lambda c, u, m: (got.append(json.loads(m.payload)), orig(c, u, m))
    admin.post(f"/devices/{n.dev}/command", json={"action": "OTA_UPDATE", "firmware_id": f["id"]}).raise_for_status()
    p = until(lambda: [g for g in got if g["action"] == "OTA_UPDATE"])[0]["parameters"]
    key = serialization.load_pem_public_key(n.prov["ota_public_key"].encode())
    key.verify(base64.b64decode(p["signature"]), img, ec.ECDSA(hashes.SHA256()))  # what ota.cpp checks
    assert httpx.get(str(admin.base_url).rstrip("/") + p["url"].split("/api/v1")[1]).content == img


def test_orders_reports_and_counts(admin, make_node):
    n = make_node("ORDER-1", name="=HYPERLINK(1)", pack_size=10)
    o = admin.post("/orders", json={"bin_id": n.bin, "qty": 40}).raise_for_status().json()
    assert o["cost"] == 4000 and admin.patch(f"/orders/{o['id']}", json={"status": "received"}).status_code == 200
    assert admin.patch(f"/orders/{o['id']}", json={"status": "received"}).status_code == 409
    c = admin.post(f"/bins/{n.bin}/count", json={"qty": 29}).json()
    assert c["difference"] == 1
    csv = admin.get("/reports/stock", params={"format": "csv"}).text
    assert "'=HYPERLINK(1)" in csv
    assert admin.get("/reports/stock", params={"format": "pdf"}).content[:5] == b"%PDF-"
    assert admin.get("/reports/stock", params={"format": "xlsx"}).content[:2] == b"PK"
    assert admin.get("/reports/stock", params={"start": "2026-02-30"}).status_code == 422
    assert admin.get("/reports/stock", params={"start": "2026-05-02", "end": "2026-05-01"}).status_code == 422


def test_validation(admin, site):
    bad = [("/sites", {"slug": "Bad Slug", "name": "x"}), ("/sites", {"slug": "ok-slug", "name": "x", "timezone": "Mars/Base"}), ("/items", {"sku": "a", "name": "a", "unit_weight_g": 0}),
           ("/badges", {"uid": "XYZ", "holder": "x"}), ("/users", {"email": "x", "name": "x", "password": PASSWORD}), ("/users", {"email": "x@y.lk", "name": "x", "password": "short"}),
           ("/devices", {"device_id": "a/b#+", "name": "x", "site_id": site["id"]})]
    for p, j in bad:
        assert admin.post(p, json=j).status_code == 422, (p, j)
    assert admin.post("/sites", json={"slug": "kandy", "name": "again"}).status_code == 409
