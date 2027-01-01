"""Stock report as JSON, CSV, Excel and PDF."""
import csv
import io
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Alert, Bin, Forecast, Movement, Tenant

COLS = [("site", "Site"), ("bin", "Bin"), ("sku", "SKU"), ("item", "Item"), ("qty", "In stock"), ("used", "Used"), ("added", "Added"), ("lost", "Unauthorised"),
        ("loss_value", "Loss value"), ("stock_value", "Stock value"), ("days_left", "Days left")]


def build(db: Session, tenant_id: int, start: datetime, end: datetime, site_id: int | None = None) -> dict:
    bins = [b for b in db.scalars(select(Bin).where(Bin.tenant_id == tenant_id)) if site_id in (None, b.device.site_id)]
    bins.sort(key=lambda b: (b.device.site.name, b.label))
    fc = {f.bin_id: f.data for f in db.scalars(select(Forecast).where(Forecast.bin_id.in_([b.id for b in bins])))}
    agg = {b.id: [0, 0, 0, 0.0] for b in bins}
    daily: dict[str, list] = {}
    dismissed = set(db.scalars(select(Alert.movement_id).where(Alert.tenant_id == tenant_id, Alert.resolution == "legitimate", Alert.movement_id.is_not(None))))
    from zoneinfo import ZoneInfo

    for m in db.execute(select(Movement.id, Movement.bin_id, Movement.time, Movement.delta_qty, Movement.authorised, Movement.value)
                        .where(Movement.tenant_id == tenant_id, Movement.time >= start, Movement.time < end)):
        a = agg.get(m.bin_id)
        if a is None:
            continue
        day = m.time.astimezone(ZoneInfo("Asia/Colombo")).date().isoformat()
        d = daily.setdefault(day, [0.0, 0.0])
        if m.delta_qty > 0:
            a[1] += m.delta_qty
        elif m.authorised or m.id in dismissed:
            a[0] -= m.delta_qty
            d[0] += m.value
        else:
            a[2] -= m.delta_qty
            a[3] += m.value
            d[1] += m.value
    rows = []
    for b in bins:
        u, ad, lo, lv = agg[b.id]
        rows.append({"bin_id": b.id, "site": b.device.site.name, "bin": b.label, "sku": b.item.sku if b.item else "", "item": b.item.name if b.item else "No item", "qty": b.qty,
                     "used": u, "added": ad, "lost": lo, "loss_value": round(lv, 2), "stock_value": round((b.qty or 0) * (b.item.unit_price if b.item else 0), 2),
                     "days_left": (fc.get(b.id) or {}).get("days_left")})
    t = db.get(Tenant, tenant_id)
    return {"company": t.name, "currency": t.currency, "start": start.isoformat(), "end": end.isoformat(), "rows": rows,
            "daily": [{"date": k, "used": round(v[0], 2), "lost": round(v[1], 2)} for k, v in sorted(daily.items())],
            "totals": {"stock_value": round(sum(r["stock_value"] for r in rows), 2), "loss_value": round(sum(r["loss_value"] for r in rows), 2),
                       "used_value": round(sum(v[0] for v in daily.values()), 2), "lost_units": sum(r["lost"] for r in rows)}}


def _cell(v):
    v = "" if v is None else v
    # Stop a spreadsheet from running text that starts like a formula
    return "'" + v if isinstance(v, str) and v[:1] in "=+-@\t\r" and v else v


def to_csv(r: dict) -> bytes:
    f = io.StringIO()
    w = csv.writer(f)
    w.writerow([c[1] for c in COLS])
    w.writerows([[_cell(x[c[0]]) for c in COLS] for x in r["rows"]])
    return b"\xef\xbb\xbf" + f.getvalue().encode()


def to_xlsx(r: dict) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "Stock"
    ws.append([c[1] for c in COLS])
    for x in r["rows"]:
        ws.append([_cell(x[c[0]]) for c in COLS])
    for c in ws[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="0B6B72")
    n = len(r["rows"]) + 1
    ws.append(["Total"] + [None] * 7 + [f"=SUM(I2:I{n})", f"=SUM(J2:J{n})"])
    for c in ws[n + 1]:
        c.font = Font(bold=True)
    for i, (k, t) in enumerate(COLS, 1):
        ws.column_dimensions[get_column_letter(i)].width = max(len(t), *(len(str(x[k] or "")) for x in r["rows"]), 6) + 3
        if k in ("loss_value", "stock_value"):
            for row in range(2, n + 2):
                ws.cell(row, i).number_format = "#,##0.00"
    ws.freeze_panes = "A2"
    d = wb.create_sheet("Daily")
    d.append(["Date", "Used value", "Unauthorised value"])
    for x in r["daily"]:
        d.append([x["date"], x["used"], x["lost"]])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def to_pdf(r: dict) -> bytes:
    from xml.sax.saxutils import escape

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    st, out = getSampleStyleSheet(), io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=landscape(A4), leftMargin=14 * mm, rightMargin=14 * mm, topMargin=14 * mm, bottomMargin=14 * mm, title="Stock report", author=r["company"])
    small = st["BodyText"].clone("s", fontSize=8, leading=10)
    num = small.clone("n", alignment=2)
    money = lambda v: f"{v:,.0f}"
    end = (datetime.fromisoformat(r["end"]) - timedelta(seconds=1)).date()
    t = r["totals"]
    el = [Paragraph(f"Stock report: {escape(r['company'])}", st["Title"].clone("t", alignment=0, fontSize=18)),
          Paragraph(f"{r['start'][:10]} to {end}. Stock on hand {r['currency']} {money(t['stock_value'])}. Unauthorised removals {r['currency']} {money(t['loss_value'])} ({t['lost_units']} units).", st["BodyText"]), Spacer(1, 6 * mm)]
    rows = [[Paragraph(f"<b>{c[1]}</b>", num if i > 3 else small) for i, c in enumerate(COLS)]]
    for x in r["rows"]:
        rows.append([Paragraph(escape("" if x[k] is None else money(x[k]) if k.endswith("value") else str(x[k])), num if i > 3 else small) for i, (k, _) in enumerate(COLS)])
    tb = Table(rows, colWidths=[w * mm for w in (38, 20, 24, 50, 18, 16, 16, 24, 22, 24, 17)], repeatRows=1)
    tb.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, 0), 1, colors.HexColor("#0B6B72")), ("LINEBELOW", (0, 1), (-1, -1), 0.25, colors.HexColor("#C5CFD6")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    doc.build(el + [tb])
    return out.getvalue()


def period(start: str | None, end: str | None, days=30) -> tuple[datetime, datetime]:
    from zoneinfo import ZoneInfo

    tz = ZoneInfo("Asia/Colombo")
    e = datetime.fromisoformat(end).replace(tzinfo=tz) + timedelta(days=1) if end else datetime.now(timezone.utc) + timedelta(minutes=1)
    return (datetime.fromisoformat(start).replace(tzinfo=tz) if start else e - timedelta(days=days)), e
