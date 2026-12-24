# weekly safety report as a PDF (reportlab + matplotlib charts)

import io
from datetime import date, timedelta

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet  # noqa: E402
from reportlab.lib.units import cm  # noqa: E402
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle  # noqa: E402

from app import stats  # noqa: E402
from app.config import SNAPSHOT_DIR  # noqa: E402
from app.rag import search_rules  # noqa: E402
from app.vision.rules import VIOLATION_TYPES  # noqa: E402

BLUE = "#1f4e79"
RED = "#c0392b"


def last_week():
    # monday to sunday of the previous week
    today = date.today()
    monday = today - timedelta(days=today.weekday() + 7)
    return monday, monday + timedelta(days=6)


def _chart(rows, title, color, horizontal=True):
    fig, ax = plt.subplots(figsize=(7.5, 2.6), dpi=150)
    labels = [VIOLATION_TYPES.get(r["key"], r["key"]) for r in rows]
    values = [r["count"] for r in rows]
    if horizontal:
        ax.barh(labels[::-1], values[::-1], color=color)
        for i, v in enumerate(values[::-1]):
            ax.text(v, i, f" {v}", va="center", fontsize=9)
    else:
        ax.plot(labels, values, marker="o", color=color)
        ax.fill_between(range(len(values)), values, alpha=0.15, color=color)
        ax.tick_params(axis="x", rotation=30, labelsize=8)
    ax.set_title(title, fontsize=11, loc="left")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    buf.seek(0)
    return Image(buf, width=17 * cm, height=17 * cm * 2.6 / 7.5)


def recommendations(summary, area_rows):
    tips = []
    for row in area_rows:
        if row["count"] > 5:
            tips.append(f"<b>{row['key']}</b> had {row['count']} violations: plan an extra toolbox talk "
                        f"at the start of the next shift (rule 5.4).")
    by_type = {r["key"]: r["count"] for r in summary["by_type"]}
    if by_type.get("danger_zone"):
        tips.append(f"{by_type['danger_zone']} danger zone entries: these are serious violations, "
                    "check them with the crane signal person (rules 3.1 to 3.3 and 5.3).")
    if by_type.get("no_helmet"):
        tips.append(f"{by_type['no_helmet']} workers seen without a helmet: remind the teams that helmets "
                    "are required everywhere on site (rule 1.1) and check the spare helmets at the gate.")
    if by_type.get("no_vest"):
        tips.append(f"{by_type['no_vest']} workers seen without a vest: spare vests are at the gate (rule 2.3).")
    if not tips:
        tips.append("No violation this week. Keep the same routine.")
    return tips


def build_report(session, start=None, end=None):
    if start is None or end is None:
        start, end = last_week()
    start, end = stats.to_date(start), stats.to_date(end)
    summary = stats.summary(session, start, end)
    by_area = summary["by_area"]
    daily = stats.breakdown(session, "day", start=start, end=end)
    incidents = stats.list_violations(session, 6, start=start, end=end)

    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=styles["Title"], textColor=colors.HexColor(BLUE), alignment=0)
    h2 = ParagraphStyle("h2", parent=styles["Heading2"], textColor=colors.HexColor(BLUE))
    body = styles["BodyText"]

    story = [
        Paragraph("Weekly safety report", h1),
        Paragraph(f"Period: {start:%d %b %Y} to {end:%d %b %Y}", body),
        Spacer(1, 0.4 * cm),
    ]

    rate = summary["compliance_rate"]
    kpis = [
        ["Videos analyzed", "Workers seen", "Violations", "Compliance rate"],
        [summary["videos_analyzed"], summary["workers_seen"], summary["violations"],
         f"{rate:.0%}" if rate is not None else "-"],
    ]
    table = Table(kpis, colWidths=[4.25 * cm] * 4)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(BLUE)),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 1), (-1, 1), 16),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("TOPPADDING", (0, 1), (-1, 1), 8),
        ("BOTTOMPADDING", (0, 1), (-1, 1), 8),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#d0d7de")),
    ]))
    story += [table, Spacer(1, 0.2 * cm),
              Paragraph("Compliance rate = share of the workers seen who had no violation.", styles["Italic"])]

    if summary["violations"]:
        story += [Paragraph("Violations", h2),
                  _chart(summary["by_type"], "By type", RED),
                  _chart(by_area, "By area", BLUE)]
        if len(daily) > 1:
            story.append(_chart(daily, "By day", BLUE, horizontal=False))

    story.append(Paragraph("Actions for next week", h2))
    for tip in recommendations(summary, by_area):
        story.append(Paragraph(f"&bull; {tip}", body))

    if incidents:
        story.append(Paragraph("Latest incidents", h2))
        cells, row = [], []
        for inc in incidents:
            path = SNAPSHOT_DIR / inc["snapshot"] if inc["snapshot"] else None
            caption = Paragraph(
                f"<b>{inc['label']}</b><br/>{inc['area']}, {inc['occurred_at'].replace('T', ' ')}",
                ParagraphStyle("cap", parent=body, fontSize=8, leading=10),
            )
            img = Image(str(path), width=5.4 * cm, height=3.4 * cm) if path and path.exists() else Spacer(1, 3.4 * cm)
            row.append([img, caption])
            if len(row) == 3:
                cells.append(row)
                row = []
        if row:
            cells.append(row + [""] * (3 - len(row)))
        story.append(Table(cells, colWidths=[5.8 * cm] * 3))

    rules = search_rules("what to do when a violation is detected", top_k=2)
    if rules:
        story.append(Paragraph("Reminder from the site rules", h2))
        for r in rules:
            story.append(Paragraph(f"<i>{r['text']}</i>", body))

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.6 * cm,
                            bottomMargin=1.6 * cm, title="Weekly safety report")
    doc.build(story)
    return buf.getvalue()
