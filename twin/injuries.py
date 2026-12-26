"""Injury markers for the digital twin, built from the athlete's own numbers.

Two kinds of marker, and the page labels which is which:

- "ثبت‌شده": a body region the athlete or the coach recorded as painful. Its
  colour follows how much the athlete's own recorded numbers aggravate it.
- "بالقوه": no pain recorded. The marker follows a plain training rule (high
  load score, low recovery, short sleep, the lead side of the stance) and is
  labelled as a rule, never as a measured injury.

Nothing is invented: every marker carries the numbers it was built from, and a
marker is dropped when its inputs are missing. The load score, fatigue and
recovery come from the twin state (recorded tests and real device data), sleep
and HRV come from real sensor snapshots only.
"""

REGION_FA = {
    "head": "سر و صورت",
    "rightshoulder": "شانهٔ راست",
    "leftshoulder": "شانهٔ چپ",
    "rightelbow": "آرنج راست",
    "leftelbow": "آرنج چپ",
    "righthand": "مچ و دست راست",
    "lefthand": "مچ و دست چپ",
    "chest": "قفسهٔ سینه و دنده",
    "spine": "کمر و ستون فقرات",
    "rightknee": "زانوی راست",
    "leftknee": "زانوی چپ",
    "rightankle": "مچ پای راست",
    "leftankle": "مچ پای چپ",
}

PREVENT = {
    "head": "کار دفاعی سر و گردن، ضربه‌گیر استاندارد، و توقف تمرین پس از ضربهٔ محکم.",
    "rightshoulder": "گرم‌کردن شانه و تقویت روتاتور کاف پیش از کار با کیسه و میت.",
    "leftshoulder": "گرم‌کردن شانه و تقویت روتاتور کاف پیش از کار با کیسه و میت.",
    "rightelbow": "بستن درست مچ در مشت‌بندی و پرهیز از کشیدن ضربه با آرنج صاف.",
    "leftelbow": "بستن درست مچ در مشت‌بندی و پرهیز از کشیدن ضربه با آرنج صاف.",
    "righthand": "بند مشت و دستکش مناسب، تمرین ضربه روی کیسهٔ نرم‌تر در شروع.",
    "lefthand": "بند مشت و دستکش مناسب، تمرین ضربه روی کیسهٔ نرم‌تر در شروع.",
    "chest": "تمرین تنفس و تقویت میان‌تنه، پرهیز از گرفتن ضربهٔ مستقیم به دنده.",
    "spine": "تقویت میان‌تنه و کمر، کشش پس از تمرین، درست کردن فرم نشستن و بلند کردن.",
    "rightknee": "گرم‌کردن و تقویت چهارسر، کفش مناسب، پرهیز از چرخش روی پای ثابت.",
    "leftknee": "گرم‌کردن و تقویت چهارسر، کفش مناسب، پرهیز از چرخش روی پای ثابت.",
    "rightankle": "تقویت مچ پا و تعادل، بستن مچ در تمرین‌های پرشی و چرخشی.",
    "leftankle": "تقویت مچ پا و تعادل، بستن مچ در تمرین‌های پرشی و چرخشی.",
}


def _num(v):
    try:
        if v is None or v == "":
            return None
        return float(v)
    except (TypeError, ValueError):
        return None


def _aggravators(twin):
    """وضعیت‌های واقعی که ریسک آسیب را بالا می‌برند، همراه با همان عدد."""
    out = []
    load = _num(twin.get("load"))
    fatigue = _num(twin.get("fatigue"))
    recovery = _num(twin.get("recovery"))
    sleep = _num(twin.get("sleep_h"))
    hrv = _num(twin.get("hrv"))
    if fatigue is not None and fatigue >= 70:
        out.append(("خستگی بالا", f"خستگی {int(round(fatigue))} از ۱۰۰"))
    if recovery is not None and recovery < 50:
        out.append(("ریکاوری کم", f"ریکاوری {int(round(recovery))} از ۱۰۰"))
    if sleep is not None and sleep < 7:
        out.append(("خواب کم", f"خواب {sleep:g} ساعت"))
    if load is not None and load >= 75:
        out.append(("بار تمرین بالا", f"بار تمرین {int(round(load))} از ۱۰۰"))
    if hrv is not None and hrv < 30:
        out.append(("HRV پایین", f"HRV {int(round(hrv))} میلی‌ثانیه"))
    return out


def injury_map(boxer, twin, body=None):
    """Return the markers plus the honest basis and what data is missing."""
    twin = twin or {}
    body = body or {}
    agg = _aggravators(twin)
    flagged = [r.strip() for r in (getattr(boxer, "pain_points", "") or "").split(",") if r.strip()]
    flagged = [r for r in flagged if r in REGION_FA]
    points = []

    for key in flagged:
        level = 3 if len(agg) >= 2 else 2
        why = "درد ثبت‌شده"
        if agg:
            why += " · " + "، ".join(a[1] for a in agg)
        points.append({
            "bone": key, "label": REGION_FA[key], "level": level,
            "kind": "ثبت‌شده", "why": why, "prevent": PREVENT.get(key, ""),
        })

    if not flagged and agg:
        # قاعدهٔ تمرینی: مفاصل پرکار و سمت جلوی دست (lead) در حالت ایستادن ورزشکار.
        lead = "left" if str(getattr(boxer, "stance", "orthodox")) == "southpaw" else "right"
        level = 2 if len(agg) >= 2 else 1
        for key in (lead + "shoulder", lead + "hand", "chest", lead + "knee"):
            points.append({
                "bone": key, "label": REGION_FA[key], "level": level,
                "kind": "بالقوه",
                "why": "قاعدهٔ تمرینی (سمت جلوی دست + " + "، ".join(a[1] for a in agg) + ")",
                "prevent": PREVENT.get(key, ""),
            })

    missing = []
    if not flagged:
        missing.append("نقطهٔ درد ثبت‌شده‌ای وارد نشده")
    if _num(twin.get("sleep_h")) is None:
        missing.append("خواب (ساعت) از دستگاه")
    if _num(twin.get("hrv")) is None:
        missing.append("HRV از دستگاه")
    if _num(twin.get("load")) is None:
        missing.append("بار تمرین")

    return {
        "points": points,
        "basis": [f"{name}: {val}" for name, val in agg],
        "missing": missing,
        "flagged": flagged,
        "note": "نقاط «ثبت‌شده» از خود ورزشکار می‌آید؛ نقاط «بالقوه» یک قاعدهٔ تمرینی است، نه آسیب اندازه‌گیری‌شده.",
    }
