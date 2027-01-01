"""MQTT connection: receives node data, sends commands, manages node logins."""
import json
import logging
import secrets
import threading
import time
from datetime import datetime, timezone

import paho.mqtt.client as paho
from sqlalchemy import select

from . import ingest
from .alerts import after_commit
from .config import settings
from .db import SessionLocal
from .models import Badge, Bin, Command, Device, Tenant

log = logging.getLogger("stocksense.mqtt")
DYNSEC = "$CONTROL/dynamic-security/v1"
client: paho.Client | None = None
stats = {"received": 0, "stored": 0, "rejected": 0, "connected": False}


def start():
    global client
    client = paho.Client(paho.CallbackAPIVersion.VERSION2, client_id="stocksense-backend", clean_session=False)
    if settings.mqtt_username:
        client.username_pw_set(settings.mqtt_username, settings.mqtt_password)
    if settings.mqtt_ca:
        client.tls_set(ca_certs=settings.mqtt_ca)
    # Acknowledge only after the database commit: if the server stops in between,
    # the broker delivers the message again.
    client.manual_ack_set(True)
    client.max_inflight_messages_set(200)
    client.on_connect, client.on_disconnect, client.on_message = _connected, _disconnected, _message
    client.reconnect_delay_set(1, 15)
    client.connect_async(settings.mqtt_host, settings.mqtt_port, keepalive=30)
    client.loop_start()


def stop():
    if client:
        client.disconnect()
        client.loop_stop()


def _connected(c, _u, _f, rc, _p):
    if rc.is_failure:
        log.error("broker refused the connection: %s", rc)
        return
    stats["connected"] = True
    c.subscribe([(f"stocksense/+/+/+/{t}", 1) for t in ("telemetry", "events", "status", "cmd/response")])
    log.info("connected to broker")


def _disconnected(*_):
    stats["connected"] = False


def _message(c, _u, m):
    stats["received"] += 1
    try:
        msg = json.loads(m.payload)
    except ValueError:
        stats["rejected"] += 1
        c.ack(m.mid, m.qos)
        return
    for attempt in range(1, 1000):
        db = SessionLocal()
        try:
            ingest.handle(db, m.topic, msg)
            db.commit()
            after_commit(db)
            stats["stored"] += 1
            break
        except ingest.BadMessage as e:
            db.rollback()
            stats["rejected"] += 1
            log.warning("ignored message on %s: %s", m.topic, e)
            break
        except (KeyError, TypeError, ValueError, AttributeError) as e:
            db.rollback()
            stats["rejected"] += 1
            log.warning("malformed message on %s: %r", m.topic, e)
            break
        except Exception as e:  # database away: hold the message and try again
            db.rollback()
            log.error("storing failed (attempt %d): %s", attempt, type(e).__name__)
            time.sleep(min(attempt, 10))
        finally:
            db.close()
    c.ack(m.mid, m.qos)


def topic_for(db, d: Device) -> str:
    return f"stocksense/{db.get(Tenant, d.tenant_id).slug}/{d.site.slug}/{d.device_id}"


def send_command(db, d: Device, action: str, params: dict, issued_by="system") -> Command:
    c = Command(id=f"cmd_{secrets.token_hex(8)}", device_id=d.id, action=action, issued_by=issued_by)
    db.add(c)
    db.commit()
    payload = {"command_id": c.id, "action": action, "parameters": params, "issued_by": issued_by, "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    if client and stats["connected"]:
        client.publish(topic_for(db, d) + "/cmd", json.dumps(payload), qos=1)
    else:
        c.status, c.detail = "error", "the message broker is not connected"
        db.commit()
    return c


def push_config(device_pk: int):
    """Send the whole configuration. Repeating it does no harm, so it goes out on every reconnect."""
    with SessionLocal() as db:
        d = db.get(Device, device_pk)
        if not d:
            return
        bins = {b.channel: b for b in db.scalars(select(Bin).where(Bin.device_id == d.id))}
        chans = []
        for ch in (1, 2, 3):
            b = bins.get(ch)
            chans.append({"channel": ch, "enabled": bool(b), **({"unit_weight_g": b.item.unit_weight_g if b.item else 0, "capacity_g": b.capacity_g,
                                                                 "min_qty": b.min_qty, "bulk_qty": b.bulk_qty} if b else {})})
        s = d.site
        badges = list(db.scalars(select(Badge.uid).where(Badge.tenant_id == d.tenant_id, Badge.active).limit(32)))
        send_command(db, d, "SET_CONFIG", {"channels": chans, "badges": badges, "telemetry_interval_s": d.interval_s, "temp_max_c": s.temp_max_c, "hum_max_pct": s.hum_max_pct,
                                           "open_hour": -1 if s.open_hour is None else s.open_hour, "close_hour": -1 if s.close_hour is None else s.close_hour})


# ------------------------------------------------------- node logins on the broker
_wait = threading.Lock()


def _dynsec(commands: list[dict]):
    if not (settings.mqtt_dynsec and client):
        return
    with _wait:
        client.publish(DYNSEC, json.dumps({"commands": commands}), qos=1).wait_for_publish(5)


def create_login(db, d: Device) -> tuple[str, str]:
    """Give a node its own login, limited to its own topics."""
    pw, base = secrets.token_urlsafe(24), topic_for(db, d)
    role = f"node-{d.device_id}"
    acls = [{"acltype": "publishClientSend", "topic": f"{base}/{t}", "allow": True} for t in ("telemetry", "events", "status", "cmd/response")]
    acls += [{"acltype": a, "topic": f"{base}/cmd", "allow": True} for a in ("subscribeLiteral", "publishClientReceive")]
    _dynsec([{"command": "deleteClient", "username": d.device_id}, {"command": "deleteRole", "rolename": role}])
    _dynsec([{"command": "createRole", "rolename": role, "acls": acls},
             {"command": "createClient", "username": d.device_id, "password": pw, "clientid": d.device_id, "roles": [{"rolename": role}]}])
    return d.device_id, pw


def delete_login(device_id: str):
    _dynsec([{"command": "deleteClient", "username": device_id}, {"command": "deleteRole", "rolename": f"node-{device_id}"}])
