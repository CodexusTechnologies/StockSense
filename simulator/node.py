"""A simulated StockSense node.

The physics (load cell, noise, temperature, battery) is invented here. Everything
after the analogue-to-digital converter is the real firmware core, loaded from
firmware/build/libstocksense_core.so, so filtering, event detection, the flash
queue and the JSON all behave exactly as on the ESP32.
"""
import ctypes as C
import json
import math
import os
import queue
import random
import ssl
import threading
import time
from pathlib import Path

import paho.mqtt.client as paho

LIB = Path(os.environ.get("STOCKSENSE_CORE", Path(__file__).parent.parent / "firmware/build/libstocksense_core.so"))
FW = "1.0.0"


def load_core():
    lib = C.CDLL(str(LIB))
    f, i, u, p = C.c_float, C.c_int, C.c_uint32, C.c_void_p
    for name, res, args in (
        ("ss_new", p, [C.c_char_p, C.c_char_p, u, u]), ("ss_free", None, [p]), ("ss_channel", None, [p, i, f, i, f, f, i, i]), ("ss_node", None, [p, u, f, f, i, i]),
        ("ss_badges", None, [p, C.c_char_p, i]), ("ss_clock", None, [p, u]), ("ss_sample", None, [p, i, i, u]), ("ss_badge", None, [p, C.c_char_p, u]), ("ss_climate", None, [p, f, f]),
        ("ss_power", None, [p, f, f, u]), ("ss_tick", None, [p, u]), ("ss_boot", None, [p]), ("ss_tare", i, [p, i]), ("ss_calibrate", i, [p, i, f]), ("ss_weight", f, [p, i]), ("ss_qty", i, [p, i]),
        ("ss_alarm", i, [p, u]), ("ss_pending", u, [p]), ("ss_dropped", u, [p]), ("ss_peek", i, [p, u, C.c_char_p, i, C.POINTER(u), C.POINTER(i), i]), ("ss_ack", i, [p, u])):
        fn = getattr(lib, name)
        fn.restype, fn.argtypes = res, args
    return lib


class Cell:
    """5 kg or 20 kg load cell behind an HX711."""

    def __init__(self, capacity_g=5000.0):
        self.cpg = 0.512 * 8388608 / capacity_g * random.uniform(0.97, 1.03)  # 2 mV/V, gain 128
        self.offset = random.randint(-150000, 150000)
        self.grams, self.noise, self.broken = 0.0, capacity_g * 3e-5, False

    def read(self) -> int:
        return 8388607 if self.broken else round(self.offset + (self.grams + random.gauss(0, self.noise)) * self.cpg)


class Node:
    def __init__(self, device_id: str, base_topic: str, mqtt: dict, ca: str | None, bins: dict[int, dict] | None = None, interval=30, flash=704 * 1024, hz=10):
        self.id, self.base, self.lib, self.hz = device_id, base_topic, load_core(), hz
        # Sequence numbers must keep rising after a restart, as they do in flash
        self.core = self.lib.ss_new(device_id.encode(), FW.encode(), flash, int(time.time()))
        self.cells: dict[int, Cell] = {}
        self.unit: dict[int, float] = {}
        self.cfg = {"channels": {}, "interval": interval, "tmax": 35.0, "hmax": 75.0, "open": -1, "close": -1}
        for ch, b in (bins or {}).items():
            self.add_bin(ch, b.get("capacity_g", 5000), b.get("unit_weight_g", 0), b.get("qty", 0) * b.get("unit_weight_g", 0), b.get("min_qty", 0), b.get("bulk_qty", 0))
        self.temp, self.hum, self.mains, self.batt = 27.0, 58.0, True, 4.15
        self.lock, self.stop_flag, self.online = threading.RLock(), threading.Event(), False
        self.flight: dict[int, tuple[int, float]] = {}
        self.sent = 0
        self.inbox: queue.SimpleQueue = queue.SimpleQueue()  # paho callbacks only post here, so its locks never meet ours
        self.configured = threading.Event()
        c = self.client = paho.Client(paho.CallbackAPIVersion.VERSION2, client_id=device_id)
        if mqtt.get("username"):
            c.username_pw_set(mqtt["username"], mqtt["password"])
        if ca:
            ctx = ssl.create_default_context(cadata=ca)
            c.tls_set_context(ctx)
        c.will_set(f"{self.base}/status", json.dumps({"device_id": device_id, "status": "offline", "reason": "CONNECTION_LOST"}), 1, True)
        c.on_connect, c.on_disconnect, c.on_message, c.on_publish = self._up, self._down, self._cmd, self._published
        c.reconnect_delay_set(1, 3)
        self.addr = (mqtt["host"], mqtt["port"])

    # ------------------------------------------------------------ set-up
    def add_bin(self, ch, capacity, unit, grams, min_qty=0, bulk=0):
        cell = self.cells.setdefault(ch, Cell(capacity))
        cell.grams, self.unit[ch] = grams, unit
        self.cfg["channels"][ch] = [capacity, unit, min_qty, bulk]
        self.lib.ss_channel(self.core, ch - 1, cell.cpg, cell.offset, unit, capacity, min_qty, bulk)

    def start(self):
        self.lib.ss_node(self.core, self.cfg["interval"], self.cfg["tmax"], self.cfg["hmax"], -1, -1)
        self.lib.ss_clock(self.core, int(time.time()))
        self.lib.ss_power(self.core, 5.0, self.batt, 0)
        self.lib.ss_climate(self.core, self.temp, self.hum)
        self.lib.ss_boot(self.core)
        self.client.connect_async(*self.addr, keepalive=15)
        self.client.loop_start()
        threading.Thread(target=self._run, daemon=True).start()
        return self

    def stop(self):
        self.stop_flag.set()
        self.client.publish(f"{self.base}/status", json.dumps({"device_id": self.id, "status": "offline", "reason": "STOPPED"}), 1, True)
        time.sleep(0.2)
        self.client.disconnect()
        self.client.loop_stop()

    # --------------------------------------------------- things that happen
    def move(self, ch: int, units: int, badge: str | None = None):
        """Somebody adds or takes `units`, with a hand on the bin for a moment."""
        with self.lock:
            if badge:
                self.lib.ss_badge(self.core, bytes.fromhex(badge), self._ms())
            cell = self.cells[ch]
            target = max(0.0, cell.grams + units * self.unit[ch])
            cell.grams = target + random.uniform(-0.1, 0.1) * abs(units * self.unit[ch])
        time.sleep(0.25)
        cell.grams = target

    def set_network(self, up: bool):
        if up:
            self.client.reconnect()
            self.client.loop_start()
        else:
            self.client.loop_stop()
            self.online = False
            s = self.client.socket()
            if s:
                s.close()
            self.flight.clear()

    def set_mains(self, up: bool):
        self.mains = up

    def qty(self, ch):
        return self.lib.ss_qty(self.core, ch - 1)

    def pending(self):
        return self.lib.ss_pending(self.core)

    # ---------------------------------------------------------------- inner
    def _ms(self):
        return int(time.monotonic() * 1000) & 0xFFFFFFFF

    def _run(self):
        n, t0 = 0, time.monotonic()
        while not self.stop_flag.is_set():
            with self.lock:
                self._drain()
                ms = self._ms()
                self.lib.ss_clock(self.core, int(time.time()))
                for ch, cell in self.cells.items():
                    self.lib.ss_sample(self.core, ch - 1, cell.read(), ms)
                if n % self.hz == 0:
                    self.batt = max(3.0, self.batt - 3e-5) if not self.mains else min(4.18, self.batt + 1e-4)
                    self.lib.ss_climate(self.core, self.temp + 0.25 * math.sin(n / 900) + random.gauss(0, 0.05), self.hum + random.gauss(0, 0.2))
                if n % max(1, self.hz // 5) == 0:
                    self.lib.ss_power(self.core, 5.0 if self.mains else 0.0, self.batt, ms)
                self.lib.ss_tick(self.core, ms)
                self._deliver()
            n += 1
            # Between samples, keep the send window full while a backlog is waiting
            while (left := t0 + n / self.hz - time.monotonic()) > 0:
                time.sleep(min(left, 0.01 if self.flight else left))
                if self.flight and not self.inbox.empty():
                    with self.lock:
                        self._drain()
                        self._deliver()

    def _deliver(self):
        """Same window and acknowledge rule as net.cpp."""
        if not self.online:
            return
        now = time.monotonic()
        for mid, (_, sent) in list(self.flight.items()):
            if now - sent > 20:
                del self.flight[mid]
        buf, slot, ev = C.create_string_buffer(1100), C.c_uint32(), C.c_int()
        i, busy = 0, {s for s, _ in self.flight.values()}
        while len(self.flight) < 12:
            n = self.lib.ss_peek(self.core, i, buf, 1100, C.byref(slot), C.byref(ev), -58)
            i += 1
            if not n:
                return
            if slot.value in busy:
                continue
            r = self.client.publish(f"{self.base}/{'events' if ev.value else 'telemetry'}", buf.raw[:n], 1)
            if r.rc:
                return
            self.flight[r.mid] = (slot.value, now)
            busy.add(slot.value)
            self.sent += 1

    def _published(self, _c, _u, mid, *_):
        self.inbox.put(("ack", mid))

    def _drain(self):
        while not self.inbox.empty():
            kind, x = self.inbox.get()
            if kind == "ack":
                f = self.flight.pop(x, None)
                if f:
                    self.lib.ss_ack(self.core, f[0])
            elif kind == "down":
                self.flight.clear()
            else:
                self._execute(x)

    def _up(self, c, _u, _f, rc, _p):
        if rc.is_failure:
            print(f"{self.id}: broker refused: {rc}", flush=True)
            return
        c.subscribe(f"{self.base}/cmd", 1)
        c.publish(f"{self.base}/status", json.dumps({"device_id": self.id, "status": "online", "firmware_version": FW}), 1, True)
        self.online = True

    def _down(self, *_):
        self.online = False
        self.inbox.put(("down", None))

    def _cmd(self, _c, _u, m):
        self.inbox.put(("cmd", json.loads(m.payload)))

    def _execute(self, d):
        a, p, ok, detail = d["action"], d.get("parameters") or {}, True, ""
        if a == "SET_CONFIG":
            for k in p.get("channels", []):
                if k.get("enabled"):
                    ch = k["channel"]
                    old = self.cells.get(ch)
                    want = [k["capacity_g"], k["unit_weight_g"], k["min_qty"], k["bulk_qty"]]
                    if self.cfg["channels"].get(ch) != want:
                        self.add_bin(ch, *want[:2], old.grams if old else 0.0, *want[2:])
            self.cfg.update(interval=p["telemetry_interval_s"], tmax=p["temp_max_c"], hmax=p["hum_max_pct"], open=p["open_hour"], close=p["close_hour"])
            self.lib.ss_node(self.core, self.cfg["interval"], self.cfg["tmax"], self.cfg["hmax"], self.cfg["open"], self.cfg["close"])
            uids = [u for u in p.get("badges", []) if len(u) == 8]
            self.lib.ss_badges(self.core, bytes.fromhex("".join(uids)), len(uids))
            self.configured.set()
            detail = "configuration saved"
        elif a == "TARE_SCALE":
            ok = bool(self.lib.ss_tare(self.core, p["channel"] - 1))
            detail = "scale updated" if ok else "needs a steady load, and a reference mass for calibration"
        elif a == "CALIBRATE":
            ok = bool(self.lib.ss_calibrate(self.core, p["channel"] - 1, p["known_reference_weight_g"]))
            detail = "scale updated" if ok else "needs a steady load, and a reference mass for calibration"
        elif a == "IDENTIFY":
            detail = "blinking for 10 s"
        elif a == "OTA_UPDATE":
            ok, detail = False, "a simulated node cannot install firmware"
        else:
            detail = "restarting" if a == "REBOOT" else "unknown action"
            ok = a == "REBOOT"
        self.client.publish(f"{self.base}/cmd/response", json.dumps({"command_id": d["command_id"], "device_id": self.id, "status": "ok" if ok else "error", "detail": detail}), 1)
