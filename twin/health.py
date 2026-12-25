"""وارد کردن دادهٔ واقعی سلامت از فایل‌های اپ‌های سلامت.

سایت نمی‌تواند مستقیم به Health Connect یا Google Fit نگاه کند، چون دادهٔ آن‌ها داخل گوشی است.
راه واقعی: کاربر از اپ سلامت خروجی می‌گیرد و همان فایل را این‌جا می‌آورد.
این ماژول سه قالب رایج را می‌خواند و به اسنپ‌شات‌های واقعی دوقلوی دیجیتال تبدیل می‌کند:
  1) Apple Health  → export.xml
  2) Health Connect / Google Fit / Samsung Health / Garmin → CSV یا JSON
هیچ عددی ساخته نمی‌شود؛ هر مقدار مستقیماً از فایل خوانده می‌شود و اگر شاخصی در فایل نبود، خالی می‌ماند.
"""
from __future__ import annotations

import csv
import io
import json
from collections import defaultdict

MAX_DAYS = 120          # حداکثر روزهایی که از یک فایل ذخیره می‌شود
SLEEP_MAX = 16.0
STEPS_MAX = 100000
KCAL_MAX = 8000
WORKOUT_MAX = 900

# نوع‌های Apple Health → نام شاخص ما
APPLE_TYPES = {
    "HKQuantityTypeIdentifierRestingHeartRate": "resting_hr",
    "HKQuantityTypeIdentifierHeartRateVariabilitySDNN": "hrv",
    "HKQuantityTypeIdentifierHeartRate": "heart_rate",
    "HKQuantityTypeIdentifierBodyMass": "weight_kg",
    "HKQuantityTypeIdentifierStepCount": "steps",
    "HKQuantityTypeIdentifierActiveEnergyBurned": "active_kcal",
    "HKQuantityTypeIdentifierAppleExerciseTime": "workout_min",
    "HKCategoryTypeIdentifierSleepAnalysis": "sleep_h",
    "HKQuantityTypeIdentifierSleepAnalysis": "sleep_h",
}

# نام ستون‌ها در CSV/JSON (انگلیسی و فارسی)
ALIASES = {
    "date": ["date", "day", "datetime", "time", "timestamp", "start", "starttime", "تاریخ", "روز", "زمان"],
    "resting_hr": ["restinghr", "restingheartrate", "restingheartratebpm", "restinghrbpm",
                   "ضرباناستراحت", "ضرباناستراحت"],
    "hrv": ["hrv", "hrvms", "heartratevariability", "sdnn", "rmssd", "تغییرپذیریضربان"],
    "sleep_h": ["sleeph", "sleep", "sleephours", "sleeptime", "خواب", "ساعتخواب", "مدتخواب"],
    "weight_kg": ["weightkg", "weight", "bodymass", "mass", "وزن"],
    "steps": ["steps", "stepcount", "قدم", "تعدادقدم"],
    "active_kcal": ["activekcal", "activeenergy", "activeenergyburned", "calories", "kcal",
                    "کالریفعال", "کالری"],
    "workout_min": ["workoutmin", "exercise", "exerciseminutes", "activeminutes", "workoutminutes",
                    "دقیقهتمرین", "دقیقهورزش"],
    "max_hr": ["maxhr", "maximumheartrate", "hrmax", "حداکثرضربان"],
    "heart_rate": ["heartrate", "hr", "pulse", "avgheartrate", "ضربان", "ضربانقلب"],
}
METRIC_KEYS = ("resting_hr", "hrv", "sleep_h", "weight_kg", "steps", "active_kcal",
               "workout_min", "max_hr", "heart_rate")

METRIC_FA = {
    "resting_hr": "ضربان استراحت", "hrv": "HRV", "sleep_h": "خواب (ساعت)",
    "weight_kg": "وزن (کیلوگرم)", "steps": "قدم", "active_kcal": "کالری فعال",
    "workout_min": "دقیقهٔ تمرین", "max_hr": "حداکثر ضربان", "heart_rate": "ضربان روزانه",
}


def _norm_key(k: str) -> str:
    return "".join(ch for ch in (k or "").lower() if ch.isalnum() or ch == "_").replace("_", "")


def _num(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(",", "").replace("٫", ".")
    try:
        return float(s)
    except Exception:
        return None


def _median(vals):
    vals = sorted(v for v in vals if v is not None)
    if not vals:
        return None
    n = len(vals)
    mid = n // 2
    return vals[mid] if n % 2 else round((vals[mid - 1] + vals[mid]) / 2, 1)


def _day_of(raw) -> str:
    """تاریخ روز را از هر شکل رشته‌ای بیرون می‌کشد (YYYY-MM-DD)."""
    s = str(raw or "").strip()
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        return s[:10]
    if len(s) >= 8 and s[:8].isdigit():
        return f"{s[:4]}-{s[4:6]}-{s[6:8]}"
    if "/" in s:
        parts = s.split("/")
        if len(parts) == 3 and len(parts[0]) == 4:
            return f"{parts[0]}-{parts[1].zfill(2)}-{parts[2][:2].zfill(2)}"
    return ""


def _hours(start, end):
    def parse(x):
        from datetime import datetime
        s = str(x or "").strip().replace("T", " ")
        for fmt in ("%Y-%m-%d %H:%M:%S %z", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
            for cand in (s, s[:19], s[:16]):
                try:
                    return datetime.strptime(cand, fmt)
                except Exception:
                    continue
        return None
    a, b = parse(start), parse(end)
    if not a or not b or b <= a:
        return 0.0
    return round((b - a).total_seconds() / 3600.0, 1)


def _finish(days):
    """میانگین‌گیری روزانه: میانه برای ضربان‌ها، جمع برای قدم/کالری/خواب."""
    out = {}
    counts = defaultdict(int)
    for day, bucket in days.items():
        if not day:
            continue
        m = {}
        if bucket.get("resting_hr"):
            m["resting_hr"] = round(_median(bucket["resting_hr"]))
        if bucket.get("hrv"):
            m["hrv"] = round(_median(bucket["hrv"]))
        if bucket.get("heart_rate"):
            m["heart_rate"] = round(_median(bucket["heart_rate"]))
        if bucket.get("max_hr"):
            m["max_hr"] = round(max(bucket["max_hr"]))
        if bucket.get("weight_kg"):
            m["weight_kg"] = round(bucket["weight_kg"][-1], 1)
        if bucket.get("steps"):
            m["steps"] = min(int(sum(bucket["steps"])), STEPS_MAX)
        if bucket.get("active_kcal"):
            m["active_kcal"] = min(int(sum(bucket["active_kcal"])), KCAL_MAX)
        if bucket.get("workout_min"):
            m["workout_min"] = min(int(sum(bucket["workout_min"])), WORKOUT_MAX)
        if bucket.get("sleep_h"):
            h = min(round(sum(bucket["sleep_h"]), 1), SLEEP_MAX)
            if h > 0:
                m["sleep_h"] = h
        if not m:
            continue
        for k in m:
            counts[k] += 1
        out[day] = m
    return {"days": out, "counts": dict(counts)}


def _apple_raw(stream):
    """رکوردهای Apple Health را از یک جریان می‌خواند و سبد خام روزها را برمی‌گرداند."""
    import xml.etree.ElementTree as ET

    days = defaultdict(lambda: defaultdict(list))
    skipped = 0
    for _event, el in ET.iterparse(stream, events=("end",)):
        if el.tag != "Record":
            el.clear()
            continue
        key = APPLE_TYPES.get(el.get("type") or "")
        if not key:
            el.clear()
            continue
        day = _day_of(el.get("startDate") or el.get("creationDate"))
        if not day:
            skipped += 1
            el.clear()
            continue
        if key == "sleep_h":
            if "Asleep" in (el.get("value") or ""):
                hrs = _hours(el.get("startDate"), el.get("endDate"))
                if 0 < hrs <= SLEEP_MAX:
                    days[day]["sleep_h"].append(hrs)
        else:
            num = _num(el.get("value"))
            if num is not None:
                days[day][key].append(num)
        el.clear()
    return days, skipped


def parse_apple(raw: bytes):
    return _apple_raw(io.BytesIO(raw))


def _row_to_metrics(row: dict):
    norm = {_norm_key(k): v for k, v in row.items()}
    out = {}
    day = ""
    for key, names in ALIASES.items():
        for n in names:
            nn = _norm_key(n)
            if nn in norm:
                if key == "date":
                    day = _day_of(norm[nn])
                else:
                    v = _num(norm[nn])
                    if v is not None:
                        out[key] = v
                break
    return day, out


def _rows_raw(rows):
    """ردیف‌های جدولی (CSV/JSON) را به سبد خام روزها تبدیل می‌کند."""
    days = defaultdict(lambda: defaultdict(list))
    skipped = 0
    for row in rows:
        if not isinstance(row, dict):
            skipped += 1
            continue
        day, m = _row_to_metrics(row)
        if not m:
            skipped += 1
            continue
        if not day:
            from datetime import date
            day = date.today().isoformat()
        for k, v in m.items():
            days[day][k].append(v)
    return days, skipped


def parse_rows(rows):
    return _finish(_rows_raw(rows)[0]), _rows_raw(rows)[1]


def parse_csv(raw: bytes):
    text = raw.decode("utf-8-sig", errors="replace")
    # جداکننده: کاما یا نقطه‌ویرگول
    sample = text[:2000]
    delim = ";" if sample.count(";") > sample.count(",") else ","
    rows = list(csv.DictReader(io.StringIO(text), delimiter=delim))
    return parse_rows(rows)


def parse_json(raw: bytes):
    data = json.loads(raw.decode("utf-8-sig", errors="replace"))
    if isinstance(data, list):
        rows = data
    elif isinstance(data, dict):
        rows = None
        for key in ("days", "rows", "records", "data", "items", "entries"):
            if isinstance(data.get(key), list):
                rows = data[key]
                break
        if rows is None:
            rows = [data]
    else:
        rows = []
    return parse_rows(rows)


def _merge_raw(target, extra):
    for day, bucket in extra.items():
        t = target[day]
        for k, vals in bucket.items():
            t[k].extend(vals)


def parse_zip(raw: bytes):
    """خروجی زیپ اپ‌های سلامت: اپل هلث (export.xml)، Health Connect، سامسونگ و… را می‌خواند."""
    import zipfile

    days = defaultdict(lambda: defaultdict(list))
    skipped = 0
    kinds = []
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names = [n for n in z.namelist() if not n.endswith("/")]
        for n in names:
            low = n.lower()
            try:
                if low.endswith(".xml"):
                    with z.open(n) as fh:
                        head = fh.read(4000)
                        fh.seek(0)
                        if b"<HealthData" in head or b"HKQuantityTypeIdentifier" in head:
                            got, sk = _apple_raw(fh)
                            _merge_raw(days, got)
                            skipped += sk
                            if "Apple Health" not in kinds:
                                kinds.append("Apple Health")
                elif low.endswith(".json"):
                    got, sk = _rows_raw(_json_rows(z.read(n)))
                    _merge_raw(days, got)
                    skipped += sk
                    if "JSON" not in kinds:
                        kinds.append("JSON")
                elif low.endswith(".csv"):
                    got, sk = _rows_raw(_csv_rows(z.read(n)))
                    _merge_raw(days, got)
                    skipped += sk
                    if "CSV" not in kinds:
                        kinds.append("CSV")
            except Exception:
                skipped += 1
    label = "ZIP" + (" (" + "، ".join(kinds) + ")" if kinds else "")
    return _finish(days), skipped, label


def _json_rows(raw: bytes):
    data = json.loads(raw.decode("utf-8-sig", errors="replace"))
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("days", "rows", "records", "data", "items", "entries"):
            if isinstance(data.get(key), list):
                return data[key]
        return [data]
    return []


def _csv_rows(raw: bytes):
    text = raw.decode("utf-8-sig", errors="replace")
    sample = text[:2000]
    delim = ";" if sample.count(";") > sample.count(",") else ","
    return list(csv.DictReader(io.StringIO(text), delimiter=delim))


def detect_and_parse(name: str, raw: bytes):
    """قالب فایل را از پسوند و محتوا تشخیص می‌دهد و می‌خواند."""
    low = (name or "").lower()
    head = raw[:400].lstrip()
    if low.endswith(".zip") or raw[:2] == b"PK":
        return parse_zip(raw)
    if low.endswith(".xml") or head.startswith(b"<?xml") or b"<HealthData" in raw[:2000]:
        parsed, skipped = parse_apple(raw)
        return parsed, skipped, "Apple Health"
    if low.endswith(".json") or head.startswith(b"{") or head.startswith(b"["):
        parsed, skipped = parse_json(raw)
        return parsed, skipped, "JSON"
    parsed, skipped = parse_csv(raw)
    return parsed, skipped, "CSV"


def save_snapshots(boxer, parsed, limit=MAX_DAYS):
    """هر روزِ فایل را به یک اسنپ‌شات واقعی تبدیل می‌کند (منبع: اپ سلامت)."""
    from datetime import datetime, time

    from django.utils import timezone

    from . import services
    from .models import TwinSnapshot

    created = 0
    for day in sorted(parsed.get("days", {}))[-limit:]:
        metrics = parsed["days"][day]
        if not metrics:
            continue
        snap = services.build_snapshot(
            boxer, source="health", note=f"وارد شده از فایل اپ سلامت ({day})", metrics=metrics,
            strict=True,
        )
        try:
            dt = timezone.make_aware(datetime.combine(
                datetime.strptime(day, "%Y-%m-%d").date(), time(9, 0)))
        except Exception:
            dt = timezone.now()
        TwinSnapshot.objects.filter(pk=snap.pk).update(created_at=dt)
        created += 1
    return created
