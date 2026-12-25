"""روند شاخص‌های ورزشکار: سری زمانی، نمودار، تحلیل و خروجی گرفتن.

همه‌چیز با کد و دادهٔ خود سایت ساخته می‌شود: هیچ کتابخانهٔ نمودار بیرونی،
هیچ سرویس ابری و هیچ هزینه‌ای. نمودار به‌صورت SVG در سرور ساخته می‌شود تا
هم روی گوشی سبک باشد و هم در فایل خروجی قابل چاپ باشد.
"""
import csv
import io
import threading

from django.db import close_old_connections

_LOCK = threading.Lock()


def clean_text(text):
    """حذف نشانه‌های مارک‌داون از خروجی مدل."""
    import re

    text = (text or "").replace("**", "")
    text = re.sub(r"^\s*#+\s*", "", text, flags=re.M)
    return re.sub(r"\n{3,}", "\n\n", text).strip()

TWIN_FIELDS = [
    ("readiness", "آمادگی", "%"),
    ("fatigue", "خستگی", "%"),
    ("recovery", "ریکاوری", "%"),
    ("sleep_h", "خواب", "ساعت"),
    ("resting_hr", "ضربان استراحت", "bpm"),
    ("hrv", "HRV", "ms"),
    ("weight_kg", "وزن", "kg"),
]


def score_series(boxer):
    """تاریخچهٔ نمره‌های تست را بر پایهٔ هر تست گروه می‌کند (قدیمی به تازه)."""
    from academy.models import TestScore

    groups = {}
    rows = (TestScore.objects.filter(boxer=boxer)
            .select_related("test", "test__term").order_by("date"))
    for score in rows:
        groups.setdefault(score.test, []).append(score)
    return groups


def twin_series(boxer, limit=90):
    snaps = list(boxer.twin_snapshots.order_by("created_at")[:limit])
    snaps.reverse()
    return snaps


def _svg(points, width=340, height=110, colour="#4fd1ff"):
    """نمودار خطی ساده به‌صورت SVG."""
    if len(points) < 2:
        return ""
    values = [p[1] for p in points]
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1
    pad = 8
    step = (width - pad * 2) / (len(points) - 1)
    coords = []
    for index, (_date, value) in enumerate(points):
        x = pad + index * step
        y = height - pad - ((value - lo) / span) * (height - pad * 2)
        coords.append((round(x, 1), round(y, 1)))
    line = " ".join(f"{x},{y}" for x, y in coords)
    area = f"{pad},{height - pad} " + line + f" {width - pad},{height - pad}"
    dots = "".join(f'<circle cx="{x}" cy="{y}" r="2.6" fill="{colour}"/>' for x, y in coords)
    last = coords[-1]
    return (f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" '
            f'role="img" aria-label="نمودار روند">'
            f'<polygon points="{area}" fill="{colour}" opacity="0.12"/>'
            f'<polyline points="{line}" fill="none" stroke="{colour}" stroke-width="2.4" '
            f'stroke-linejoin="round" stroke-linecap="round"/>'
            f'{dots}<circle cx="{last[0]}" cy="{last[1]}" r="4.5" fill="{colour}"/>'
            f'<text x="{pad}" y="12" fill="#8fa3b5" font-size="11">{hi:.2f}</text>'
            f'<text x="{pad}" y="{height - 1}" fill="#8fa3b5" font-size="11">{lo:.2f}</text>'
            f'</svg>')


def _series_card(title, unit, points, higher_better=True):
    """یک کارت روند: عنوان، آخرین مقدار، درصد تغییر و نمودار."""
    values = [p[1] for p in points]
    first, last = values[0], values[-1]
    delta = last - first
    pct = (delta / abs(first) * 100) if first else 0
    if abs(pct) < 2:
        state, colour, fa = "stable", "#ffd166", "بدون تغییر محسوس"
    else:
        good = (delta > 0) if higher_better else (delta < 0)
        state = "up" if good else "down"
        colour = "#39e6a0" if good else "#ff8080"
        fa = "بهبود" if good else "افت"
    return {
        "title": title, "unit": unit, "points": points,
        "first": round(first, 2), "last": round(last, 2),
        "best": round(max(values), 2), "worst": round(min(values), 2),
        "count": len(values), "delta": round(delta, 2), "pct": round(pct, 1),
        "state": state, "state_fa": fa, "colour": colour,
        "svg": _svg(points, colour=colour),
        "first_date": points[0][0], "last_date": points[-1][0],
    }


def build_report(boxer):
    """گزارش کامل روند: نمودار تست‌ها و شاخص‌های دوقلو + جمله‌های تحلیل."""
    charts = []
    for test, scores in score_series(boxer).items():
        if len(scores) < 2:
            continue
        points = [(s.date, float(s.value)) for s in scores]
        chart = _series_card(f"{test.name} ({test.term.code})", test.unit, points,
                             higher_better=test.direction == "higher")
        charts.append(chart)
    charts.sort(key=lambda c: -c["count"])

    twins = twin_series(boxer)
    twin_charts = []
    for field, label, unit in TWIN_FIELDS:
        points = []
        for snap in twins:
            value = getattr(snap, field)
            if value is not None:
                points.append((snap.created_at.date(), float(value)))
        if len(points) < 2:
            continue
        higher = field not in {"fatigue", "resting_hr", "weight_kg"}
        twin_charts.append(_series_card(label, unit, points, higher_better=higher))

    summary = build_summary(charts, twin_charts, boxer)
    return {"charts": charts, "twin_charts": twin_charts, "summary": summary,
            "has_data": bool(charts or twin_charts)}


def build_summary(charts, twin_charts, boxer):
    """تحلیل خودکار و بدون مدل: درصد تغییر، بهترین/بدترین و تعداد داده."""
    lines = []
    improving = [c for c in charts if c["state"] == "up"]
    dropping = [c for c in charts if c["state"] == "down"]
    if not charts and not twin_charts:
        return ["برای نمودار روند حداقل دو آزمون ثبت‌شده لازم است. "
                "با ثبت آزمون تازه در ترم بعد، نمودار ساخته می‌شود."]
    if improving:
        names = "، ".join(f"{c['title']} ({c['pct']:+}%)" for c in improving[:3])
        lines.append(f"در حال بهبود: {names}.")
    if dropping:
        names = "، ".join(f"{c['title']} ({c['pct']:+}%)" for c in dropping[:3])
        lines.append(f"افت دارد، باید در برنامهٔ تمرین دیده شود: {names}.")
    if charts:
        top = max(charts, key=lambda c: c["pct"])
        low = min(charts, key=lambda c: c["pct"])
        lines.append(f"بیشترین رشد: «{top['title']}» از {top['first']} به {top['last']} "
                     f"{top['unit']} در {top['count']} آزمون.")
        if low is not top:
            lines.append(f"کمترین رشد: «{low['title']}» از {low['first']} به {low['last']} "
                         f"{low['unit']}.")
    weight = next((c for c in twin_charts if c["title"] == "وزن"), None)
    if weight:
        lines.append(f"روند وزن: از {weight['first']} به {weight['last']} کیلوگرم "
                     f"({weight['pct']:+}%).")
    recovery = next((c for c in twin_charts if c["title"] == "ریکاوری"), None)
    if recovery:
        lines.append(f"ریکاوری از {recovery['first']} به {recovery['last']} درصد؛ "
                     f"برای بار تمرینی هفتهٔ بعد به همین روند نگاه کن.")
    total = sum(c["count"] for c in charts)
    lines.append(f"پایهٔ این تحلیل {total} نتیجهٔ ثبت‌شده و {len(twin_charts)} شاخص "
                 f"اندازه‌گیری‌شدهٔ دوقلو است؛ هر عدد از دادهٔ واقعی خودت آمده.")
    return lines


def as_csv(report, boxer):
    """خروجی CSV با BOM تا در اکسل فارسی درست باز شود."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["ورزشکار", str(boxer), "تاریخ خروجی", report.get("generated_at", "")])
    writer.writerow([])
    writer.writerow(["شاخص", "تاریخ", "مقدار", "واحد", "منبع"])
    for chart in report["charts"] + report["twin_charts"]:
        for date, value in chart["points"]:
            writer.writerow([chart["title"], date, value, chart["unit"], "آزمون/دوقلوی دیجیتال"])
    buffer.seek(0)
    return "\ufeff" + buffer.read()


def ai_summary_text(boxer):
    """متن خلاصهٔ عددی که به مدل داده می‌شود (بدون دادهٔ شخصی حساس)."""
    report = build_report(boxer)
    rows = []
    for chart in report["charts"] + report["twin_charts"]:
        rows.append(f"{chart['title']}: از {chart['first']} به {chart['last']} {chart['unit']} "
                    f"({chart['pct']:+}%) در {chart['count']} اندازه‌گیری، "
                    f"بهترین {chart['best']}، بدترین {chart['worst']}")
    return "\n".join(rows) or "داده‌ای ثبت نشده است."


SYSTEM = (
    "تو مربی تحلیلگر بوکس در آکادمی خالقی هستی. فقط بر پایهٔ عددهایی که در "
    "«خلاصهٔ روند» آمده تحلیل کن و هیچ عدد تازه‌ای از خودت نساز. خروجی را در "
    "سه بخش کوتاه بنویس: «خوانش روند» (سه خط)، «نقطهٔ قوت» (دو خط)، "
    "«برنامهٔ اصلاحی» (سه خط، با تمرین مشخص). از مارک‌داون استفاده نکن."
)


def start_ai(boxer):
    boxer.trend_status = "running"
    boxer.save(update_fields=["trend_status"])
    threading.Thread(target=_run_ai, args=(boxer.pk,), daemon=True).start()
    return True


def _run_ai(boxer_id):
    close_old_connections()
    from accounts.models import BoxerProfile
    from chat.llm import generate
    from django.utils import timezone

    try:
        boxer = BoxerProfile.objects.get(pk=boxer_id)
        text = ai_summary_text(boxer)
        with _LOCK:
            out = generate(SYSTEM, f"خلاصهٔ روند ورزشکار:\n{text}\n\nتحلیل:", timeout=600,
                           options={"num_predict": 600, "temperature": 0.35})
    except Exception:  # noqa: BLE001
        BoxerProfile.objects.filter(pk=boxer_id).update(trend_status="failed")
        return
    if out:
        BoxerProfile.objects.filter(pk=boxer_id).update(
            trend_status="done", trend_analysis=clean_text(out), trend_at=timezone.now())
    else:
        BoxerProfile.objects.filter(pk=boxer_id).update(trend_status="failed")
