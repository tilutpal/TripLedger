from io import BytesIO
from textwrap import wrap

from fastapi import APIRouter, Response
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from sqlalchemy import select

from .auth import Me
from .db import DB, access, check
from .ledger import balances
from .models import Day, Item, Media, Summary, now
from .runtime import read
from .runtime import store as cache
from .storage import store

router = APIRouter(prefix="/api/trips/{tid}", tags=["Trip report"])


def regenerate(db, t):
    ledger = balances(db, t.id)
    total = ledger["total"]
    n = len(ledger["members"])
    # Half-up average is informational, never used for allocating shares.
    average = (total * 2 + n) // (2 * n)
    completed = [
        {"title": i.title, "location": i.location, "kind": i.kind, "date": str(day)}
        for i, day in db.execute(
            select(Item, Day.date)
            .join(Day, Item.day_id == Day.id)
            .where(Item.trip_id == t.id, Item.status == "Completed")
            .order_by(Day.date, Item.position)
        )
    ]
    media = db.execute(
        select(Media.id, Media.mime, Media.caption)
        .filter_by(trip_id=t.id, purpose="gallery")
        .order_by(Media.id.desc())
    ).all()
    photos = sum(m.startswith("image") for _, m, _ in media)
    report = db.scalar(select(Summary).filter_by(trip_id=t.id)) or Summary(trip_id=t.id)
    report.data = dict(
        **ledger,
        name=t.name,
        start=str(t.start),
        end=str(t.end),
        duration=(t.end - t.start).days + 1,
        currency=t.currency,
        budget=t.budget,
        remaining=t.budget - total,
        destinations=t.destinations,
        visited=list(
            dict.fromkeys(
                i["location"] or i["title"]
                for i in completed
                if i["location"] or i["kind"] == "Destination"
            )
        ),
        activities=completed,
        average=average,
        photos=photos,
        videos=len(media) - photos,
        memories=[{"id": k, "mime": m, "caption": c} for k, m, c in media[:4]],
    )
    report.generated = now()
    db.add(report)


def fetch(db, tid, uid):
    access(db, tid, uid)
    report = db.scalar(select(Summary).filter_by(trip_id=tid))
    check(report, "Complete this trip to generate its report", 409)
    return report


@router.get("/summary")
def summary(tid: int, db: DB, me: Me):
    report = fetch(db, tid, me.id)
    return {**report.data, "generated": report.generated}


def money(amount, currency):
    digits = {"JPY": 0, "KWD": 3}.get(currency, 2)
    whole, rest = divmod(abs(amount), 10**digits)
    return (
        currency
        + " "
        + ("-" if amount < 0 else "")
        + str(whole)
        + (f".{rest:0{digits}}" if digits else "")
    )


def render(data, paths):
    out = BytesIO()
    pdf = canvas.Canvas(out, pagesize=A4)
    pdf.setTitle("TripLedger travel report")
    y = 0

    def space(height):
        nonlocal y
        if y < height + 44:
            if y:
                pdf.showPage()
            pdf.setFillColorRGB(0.04, 0.25, 0.24)
            pdf.setFont("Helvetica-Bold", 15)
            pdf.drawString(44, 790, "TripLedger     /     Trip report")
            y = 754

    def line(value, bold=False):
        nonlocal y
        for part in wrap(value, 56 if bold else 80):
            space(25)
            pdf.setFont("Helvetica-Bold" if bold else "Helvetica", 14 if bold else 11)
            pdf.drawString(44, y, part)
            y -= 23 if bold else 17

    def cash(a):
        return money(a, data["currency"])

    line(data["name"], True)
    line(f"{data['start']} to {data['end']}   /   {data['duration']} days")
    line("Planned destinations: " + data["destinations"])
    line(
        "Visited (completed entries): "
        + (", ".join(data["visited"]) or "None recorded")
    )
    line("Spending", True)
    for key in ["budget", "total", "remaining", "average"]:
        line(key.capitalize() + ": " + cash(data[key]))
    for label, amount in data["categories"].items():
        line(label + "   " + cash(amount))
    names = {}
    line("Member contributions", True)
    for m in data["members"]:
        names[m["id"]] = m["name"]
        line(
            f"{m['name']} / Paid {cash(m['paid'])} / Share {cash(m['share'])} / Net {cash(m['net'])}"
        )
    line("Recommended settlements", True)
    if not data["suggestions"]:
        line("All settled")
    for s in data["suggestions"]:
        line(f"{names[s['sender']]} to {names[s['recipient']]}   {cash(s['amount'])}")
    line("Completed activities", True)
    for a in data["activities"]:
        line(f"{a['date']}   {a['title']}   {a['location']}")
    line(f"Memories   /   {data['photos']} photos, {data['videos']} videos", True)
    for m in data["memories"]:
        path = paths.get(m["id"])
        if path and path.is_file():
            space(130)
            pdf.drawImage(
                str(path),
                44,
                y - 100,
                width=170,
                height=100,
                preserveAspectRatio=True,
                anchor="w",
            )
            y -= 115
        line(m["caption"] or m["mime"])
    pdf.save()
    return out.getvalue()


@router.get("/report.pdf")
def download(tid: int, db: DB, me: Me):
    import base64

    report = fetch(db, tid, me.id)
    key = f"pdf:{tid}:{report.generated.isoformat()}"
    cached = read(key)
    if cached:
        raw = base64.b64decode(cached)
    else:
        paths = {
            mid: store.path(name + ".thumb.jpg")
            for mid, name in db.execute(
                select(Media.id, Media.filename)
                .filter_by(trip_id=tid, purpose="gallery")
                .order_by(Media.id.desc())
                .limit(4)
            )
        }
        raw = render(report.data, paths)
        if len(raw) < 1000000:
            cache(key, base64.b64encode(raw).decode(), 120)
    return Response(
        raw,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="trip-{tid}.pdf"'},
    )
