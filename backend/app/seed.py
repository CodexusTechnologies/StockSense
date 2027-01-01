"""Creates a demonstration company with 120 days of invented history.

    python -m app.seed

Everything here is made up: the company, people, items and prices.
"""
import argparse
import math
import os
import secrets
from datetime import date, datetime, timedelta, timezone

import numpy as np
from sqlalchemy import insert, select

from .db import init_db, session
from .models import Alert, Badge, Bin, Device, EnvReading, Item, Movement, Reading, Site, Tenant, User
from .security import hash_password

UTC = timezone.utc
SITES = [("colombo-pharmacy", "Colombo Pharmacy", "Galle Road, Colombo 03", 8, 21, 30, 70), ("katunayake-factory", "Katunayake Factory", "Free Trade Zone, Katunayake", 6, 22, 35, 75),
         ("matale-spices", "Matale Spice Store", "Trincomalee Street, Matale", 7, 19, 32, 65)]
NODES = [(0, "SS-DEMO-01", "Dispensary shelf"), (0, "SS-DEMO-02", "Consumables shelf"), (1, "SS-DEMO-03", "Sewing line A"), (1, "SS-DEMO-04", "Trims store"), (2, "SS-DEMO-05", "Drying room")]
# sku, English, Sinhala, Tamil, unit, grams, LKR, supplier, lead, cover, pack, full, per day, pattern
ITEMS = [
    ("MED-PARA", "Paracetamol 500 mg strips", "පැරසිටමෝල් 500 mg තීරු", "பாராசிட்டமால் 500 mg அட்டைகள்", "strips", 7.5, 32, "Lanka Medi Supplies", 4, 14, 50, 480, 22, "retail"),
    ("MED-ORS", "ORS sachets", "ජීවනී පැකට්", "ORS பொதிகள்", "sachets", 21.5, 45, "Lanka Medi Supplies", 4, 14, 25, 200, 7, "retail"),
    ("MED-GAUZE", "Sterile gauze packs", "විෂබීජහරිත ගෝස් පැකට්", "கிருமி நீக்கிய துணி பொதிகள்", "packs", 12, 85, "Lanka Medi Supplies", 6, 21, 20, 260, 6, "retail"),
    ("CON-GLOVE", "Nitrile gloves, pairs", "නයිට්‍රයිල් අත්වැසුම්", "நைட்ரைல் கையுறைகள்", "pairs", 8.2, 38, "SafeHands Lanka", 7, 21, 50, 450, 16, "retail"),
    ("CON-MASK", "Surgical masks", "ශල්‍ය මුඛ ආවරණ", "அறுவை சிகிச்சை முகக்கவசங்கள்", "pcs", 3.4, 18, "SafeHands Lanka", 7, 21, 50, 900, 34, "retail"),
    ("CON-SYR", "Syringes 5 ml", "සිරින්ජ් 5 ml", "ஊசிகள் 5 ml", "pcs", 5.6, 28, "SafeHands Lanka", 7, 21, 100, 600, 15, "retail"),
    ("TRM-BTN18", "Shirt buttons 18L", "කමිස බොත්තම් 18L", "சட்டை பொத்தான்கள் 18L", "pcs", 2.1, 3.5, "Ceylon Trims", 9, 18, 500, 2200, 95, "factory"),
    ("TRM-ZIP20", "Nylon zips 20 cm", "නයිලෝන් සිප් 20 cm", "நைலான் ஜிப் 20 cm", "pcs", 6.8, 24, "Ceylon Trims", 9, 18, 100, 700, 28, "factory"),
    ("TRM-LBL", "Woven care labels", "වියන ලද ලේබල", "நெய்த லேபிள்கள்", "pcs", 1.1, 2.8, "Ceylon Trims", 9, 18, 1000, 4000, 160, "factory"),
    ("FAS-M4", "M4 x 12 mm screws", "M4 x 12 mm ඉස්කුරුප්පු", "M4 x 12 mm திருகுகள்", "pcs", 1.6, 4, "Pettah Fasteners", 5, 20, 500, 2800, 70, "factory"),
    ("TRM-ELAS", "Elastic cord, 1 m", "ඉලාස්ටික් නූල්, 1 m", "மீள் கயிறு, 1 m", "pcs", 4.5, 14, "Ceylon Trims", 9, 18, 200, 1000, 38, "factory"),
    ("TRM-SNAP", "Snap fasteners", "ස්නැප් බොත්තම්", "ஸ்னாப் பொத்தான்கள்", "sets", 2.6, 7, "Pettah Fasteners", 5, 20, 250, 1800, 60, "factory"),
    ("SPC-CINN", "Cinnamon quills 100 g", "කුරුඳු 100 g", "இலவங்கப்பட்டை 100 g", "packs", 104, 620, "Matale Growers", 10, 25, 5, 45, 1.6, "export"),
    ("SPC-CARD", "Cardamom 50 g", "එනසාල් 50 g", "ஏலக்காய் 50 g", "packs", 53, 980, "Matale Growers", 10, 25, 5, 85, 2.3, "export"),
    ("SPC-PEPR", "Black pepper 100 g", "ගම්මිරිස් 100 g", "கருப்பு மிளகு 100 g", "packs", 103, 410, "Matale Growers", 10, 25, 5, 46, 1.8, "export"),
]
PEOPLE = [("A4B23C99", "Nimali Perera"), ("5D1E07B2", "Ruwan Silva"), ("C3887F10", "Fathima Rizvi"), ("19AE62D4", "Tharshan Kumar")]
WEEK = {"retail": [1.15, 1.0, 0.95, 1.0, 1.2, 1.35, 0.55], "factory": [1.15, 1.1, 1.1, 1.05, 1.05, 0.6, 0.0], "export": [1.3, 1.1, 1.0, 1.0, 1.1, 0.5, 0.1]}


def demand(rng, base, pattern, day: int, dow: int) -> int:
    trend = 1 + 0.0012 * day
    return int(rng.poisson(max(0.0, base * WEEK[pattern][dow] * trend * rng.lognormal(0, 0.12))))


def run(days=120, password: str | None = None, rng_seed=7):
    init_db()
    rng = np.random.default_rng(rng_seed)
    password = password or os.environ.get("SS_DEMO_PASSWORD") or secrets.token_urlsafe(12)
    with session() as db:
        if db.scalar(select(Tenant).where(Tenant.slug == "demo")):
            print("The demonstration company already exists")
            return None
        t = Tenant(slug="demo", name="Serendib Stores (demo)")
        db.add(t)
        db.flush()
        for email, name, role, lang in (("admin@demo.lk", "Demo Admin", "admin", "en"), ("manager@demo.lk", "Demo Manager", "manager", "si"), ("viewer@demo.lk", "Demo Viewer", "viewer", "ta")):
            db.add(User(tenant_id=t.id, email=email, name=name, role=role, language=lang, password_hash=hash_password(password)))
        for uid, who in PEOPLE:
            db.add(Badge(tenant_id=t.id, uid=uid, holder=who))
        sites = [Site(tenant_id=t.id, slug=s, name=n, address=a, open_hour=o, close_hour=c, temp_max_c=tm, hum_max_pct=h) for s, n, a, o, c, tm, h in SITES]
        db.add_all(sites)
        db.flush()
        nodes = [Device(tenant_id=t.id, site_id=sites[s].id, device_id=i, name=n, firmware="1.0.0", interval_s=5) for s, i, n in NODES]
        db.add_all(nodes)
        db.flush()
        now = datetime.now(UTC)
        local_midnight = (now + timedelta(hours=5.5)).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(hours=5.5)
        for k, (sku, en, si, ta, unit, g, price, sup, lead, cover, pack, full, base, pattern) in enumerate(ITEMS):
            it = Item(tenant_id=t.id, sku=sku, name=en, name_si=si, name_ta=ta, unit=unit, unit_weight_g=g, unit_price=price, supplier=sup, lead_time_days=lead, cover_days=cover, pack_size=pack)
            db.add(it)
            db.flush()
            node = nodes[k // 3]
            b = Bin(tenant_id=t.id, device_id=node.id, channel=k % 3 + 1, label=f"{'ABC'[sites.index(node.site)]}{k % 6 + 1}", item_id=it.id, full_qty=full, min_qty=round(base * lead * 0.9) or 1,
                    bulk_qty=round(base * 2.5) or 3, tag_uid=f"{0xE0000001 + k * 0x1F31:08X}", capacity_g=5000 if full * g < 4800 else 20000)
            if sku.startswith("MED"):
                b.batch_no, b.expiry_date = f"LK{2600 + k}", date.today() + timedelta(days=[210, 21, 340][k])
            db.add(b)
            db.flush()
            qty, moves, reads = full, [], [(local_midnight - timedelta(days=days), full)]
            lo, hi = SITES[node.site_id - sites[0].id][3:5]
            pending = None
            for d in range(days + 1):
                day0 = local_midnight - timedelta(days=days - d)
                dow = (day0 + timedelta(hours=5.5)).weekday()
                todo = []
                if pending == d:
                    todo.append((lo + 1.2, full - qty, True))
                    pending = None
                need, n = demand(rng, base, pattern, d, dow), max(1, int(rng.integers(3, 7)) if base > 5 else int(rng.integers(1, 3)))
                split = rng.multinomial(need, np.ones(n) / n)
                todo += [(float(rng.uniform(lo + 0.3, hi - 0.3)), -int(x), True) for x in split if x]
                if rng.random() < 0.012:  # shrinkage
                    todo.append((float(rng.uniform(lo + 1, hi)), -max(1, int(base * rng.uniform(0.3, 1.1))), False))
                for hour, delta, ok in sorted(todo):
                    when = day0 + timedelta(hours=hour)
                    if when > now - timedelta(minutes=10):
                        break
                    delta = max(delta, -qty)
                    if not delta:
                        continue
                    qty += delta
                    uid, who = PEOPLE[int(rng.integers(len(PEOPLE)))] if ok else ("", "")
                    moves.append(dict(tenant_id=t.id, bin_id=b.id, item_id=it.id, time=when, event="STOCK_ADDED" if delta > 0 else "STOCK_REMOVED" if ok else "ANOMALY_UNAUTHENTICATED_REMOVAL",
                                      delta_qty=delta, qty_after=qty, delta_g=delta * g, badge_uid=uid, holder=who, authorised=ok, value=abs(delta) * price))
                    reads.append((when, qty))
                if pending is None and qty <= base * lead * 1.25:
                    pending = d + lead
            if k in (1, 8):  # leave two bins low so the demo has something to act on
                take = qty - max(1, round(b.min_qty * 0.6))
                if take > 0:
                    when = now - timedelta(minutes=9)
                    qty -= take
                    uid, who = PEOPLE[0]
                    moves.append(dict(tenant_id=t.id, bin_id=b.id, item_id=it.id, time=when, event="STOCK_REMOVED", delta_qty=-take, qty_after=qty, delta_g=-take * g, badge_uid=uid, holder=who, authorised=True, value=take * price))
                    reads.append((when, qty))
            db.execute(insert(Movement), moves)
            # Two readings an hour: enough for smooth charts without a large demo database
            grid, i, rows = local_midnight - timedelta(days=days), 0, {}
            while grid < now:
                while i + 1 < len(reads) and reads[i + 1][0] <= grid:
                    i += 1
                rows[grid] = reads[i][1]
                grid += timedelta(minutes=30)
            rows.update(dict(reads[1:]))
            db.execute(insert(Reading), [dict(bin_id=b.id, time=a, net_g=q * g, qty=q) for a, q in rows.items()])
            b.qty = b.book_qty = qty
            b.net_g, b.state_time = qty * g, now
        for j, n in enumerate(nodes):
            rows, x = [], 0.0
            for m in range(0, 30 * 48):
                when = now - timedelta(minutes=30 * (30 * 48 - m))
                h = (when + timedelta(hours=5.5)).hour + when.minute / 60
                x = 0.95 * x + rng.normal(0, 0.15)
                wave = math.sin((h - 9) / 24 * 2 * math.pi)
                base_t, base_h = [(26, 58), (26.5, 57), (29.5, 64), (28.5, 62), (27.5, 57)][j]
                rows.append(dict(device_id=n.id, time=when, temperature_c=round(base_t + 2.0 * wave + x, 2), humidity_pct=round(base_h - 5 * wave + 2 * x, 1), battery_pct=100, mains=True))
            db.execute(insert(EnvReading), rows)
            n.temperature_c, n.humidity_pct, n.battery_pct, n.last_seen = rows[-1]["temperature_c"], rows[-1]["humidity_pct"], 100, now
        # Open the alerts a live system would be showing
        from .alerts import raise_alert
        from .ingest import _stock_level

        db.flush()
        for b in db.scalars(select(Bin).where(Bin.tenant_id == t.id)).unique():
            _stock_level(db, b, now - timedelta(minutes=9))
            last = db.scalar(select(Movement).where(Movement.bin_id == b.id, Movement.authorised.is_(False)).order_by(Movement.time.desc()).limit(1))
            if last and last.time > now - timedelta(days=12):
                raise_alert(db, "ANOMALY_UNAUTHENTICATED_REMOVAL", None, b, last.time, movement_id=last.id, taken=-last.delta_qty, qty=last.qty_after)
                b.book_qty -= last.delta_qty
        for a in db.query(Alert).filter(Alert.tenant_id == t.id):
            a.received = a.time + timedelta(seconds=1)
        db.info.pop("after_commit", None)
    from .analytics.service import compute_all

    compute_all()
    print(f"Demonstration company ready. Sign in as admin@demo.lk with the password: {password}")
    return password


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    run()
