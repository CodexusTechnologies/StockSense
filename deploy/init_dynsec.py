"""Writes the broker's first login file, with one account for the backend.

    SS_MQTT_PASSWORD=... python init_dynsec.py /path/to/dynamic-security.json

Node accounts are added later by the backend, one per node, each limited to its
own topics. Anonymous access is off and everything not listed is refused.
"""
import base64
import hashlib
import json
import os
import sys

path, pw, n = sys.argv[1], os.environ["SS_MQTT_PASSWORD"], 120000
if os.path.exists(path):
    sys.exit(0)
if len(pw) < 16:
    sys.exit("SS_MQTT_PASSWORD needs at least 16 characters")
salt = os.urandom(12)
allow = lambda t, topic: {"acltype": t, "topic": topic, "priority": 0, "allow": True}
up = ("telemetry", "events", "status", "cmd/response")
doc = {
    "defaultACLAccess": {"publishClientSend": False, "publishClientReceive": False, "subscribe": False, "unsubscribe": True},
    "clients": [{"username": os.environ.get("SS_MQTT_USERNAME", "backend"), "textName": "StockSense backend", "roles": [{"rolename": "backend"}],
                 "password": base64.b64encode(hashlib.pbkdf2_hmac("sha512", pw.encode(), salt, n)).decode(), "salt": base64.b64encode(salt).decode(), "iterations": n}],
    "groups": [],
    "roles": [{"rolename": "backend", "acls": [allow("publishClientSend", "$CONTROL/dynamic-security/#"), allow("publishClientSend", "stocksense/+/+/+/cmd")]
               + [allow(a, f"stocksense/+/+/+/{t}") for t in up for a in ("subscribePattern", "publishClientReceive")]}],
}
with open(path, "w") as f:
    json.dump(doc, f, indent=1)
os.chmod(path, 0o600)
