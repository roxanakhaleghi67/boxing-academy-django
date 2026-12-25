"""Digital-twin engine.

Builds an athlete's live state from their test scores, runs what-if experiments,
and raises site/Telegram/WhatsApp alerts when the state nears a critical zone.
All maths here is deterministic sample modelling, not a medical device.
"""
from datetime import timedelta
import math

from django.utils import timezone

from .integrations import notify, notify_coach
from .models import Alert, TwinSnapshot

FACTORS = {
    "power": ["توان", "قدرت", "پرش", "پلایو", "پرتاب", "دمبل", "اسکات", "پرس"],
    "speed": ["سرعت", "دوی", "چابکی", "۳۰", "30", "واکنش", "چابک"],
    "endurance": ["استقامت", "هوازی", "راند", "vo2", "کیسه", "اینتروال", "هوازی"],
    "technique": ["تکنیک", "کار پا", "گارد", "دقت", "سایه", "ترکیبی"],
    "recovery": ["ریکاوری", "انعطاف", "خواب", "کشش", "استراحت"],
}


def clamp(v, lo=0, hi=100):
    return max(lo, min(hi, round(float(v))))


def _clampf(v, lo, hi):
    """Clamp keeping decimals (clamp() rounds to whole numbers)."""
    return max(lo, min(hi, float(v)))


def body_composition(boxer):
    """Estimate body composition and the factors that morph the digital twin.

    Published, non-medical estimates:
    - body fat: US Navy circumference formula when waist/neck/hip are given,
      otherwise the Deurenberg BMI-based equation;
    - muscle: fat-free mass index (FFMI) = fat-free mass / height^2.
    """
    height_cm = float(boxer.height_cm or 178)
    h_m = height_cm / 100.0
    weight = float(boxer.weight_kg) if boxer.weight_kg else 76.0
    bmi = round(weight / (h_m * h_m), 1)
    male = getattr(boxer, "sex", "male") != "female"

    age = 30
    if boxer.birth_date:
        age = max(15, min(80, (timezone.now().date() - boxer.birth_date).days // 365))

    waist, neck, hip = boxer.waist_cm, boxer.neck_cm, boxer.hip_cm
    bf, method = None, "Deurenberg (قد و وزن)"
    try:
        if male and waist and neck and waist > neck:
            bf = 86.010 * math.log10(waist - neck) - 70.041 * math.log10(height_cm) + 36.76
            method = "US Navy (دور اندام)"
        elif (not male) and waist and hip and neck and (waist + hip) > neck:
            bf = 163.205 * math.log10(waist + hip - neck) - 97.684 * math.log10(height_cm) - 78.387
            method = "US Navy (دور اندام)"
    except ValueError:
        bf = None
    if bf is None:
        bf = 1.20 * bmi + 0.23 * age - 10.8 * (1 if male else 0) - 5.4
    bf = round(_clampf(bf, 3.0, 55.0), 1)

    lean = weight * (1 - bf / 100.0)
    ffmi = round(lean / (h_m * h_m), 1)

    shoulder = _clampf(1 + (ffmi - 19.5) * 0.045, 0.90, 1.30)
    waist_f = _clampf(1 + (bf - 15) * 0.022, 0.85, 1.45)
    hip_f = _clampf(1 + (bf - 15) * 0.015, 0.90, 1.30)
    arm_f = _clampf(1 + (ffmi - 19.5) * 0.05, 0.90, 1.35)
    if boxer.bicep_cm:
        arm_f = _clampf(boxer.bicep_cm / 34.0, 0.85, 1.40)
    leg_f = _clampf(1 + (ffmi - 19.5) * 0.035, 0.90, 1.30)
    if boxer.thigh_cm:
        leg_f = _clampf(boxer.thigh_cm / 56.0, 0.85, 1.40)
    chest_depth = _clampf(1 + (ffmi - 19.5) * 0.03 + (bf - 15) * 0.008, 0.90, 1.30)

    if bf >= 25:
        shape = "اضافه‌وزن"
    elif bmi < 18.5:
        shape = "لاغر"
    elif ffmi >= 23 and bf <= 15:
        shape = "عضلانی و خشک"
    elif ffmi >= 21:
        shape = "ورزشی"
    else:
        shape = "متوسط"

    return {
        "bmi": bmi, "bf": bf, "ffmi": ffmi,
        "lean_mass": round(lean, 1), "fat_mass": round(weight - lean, 1),
        "shape": shape, "method": method, "age": age,
        "measured": all([boxer.waist_cm, boxer.neck_cm]),
        "factors": {
            "shoulder": round(shoulder, 3), "waist": round(waist_f, 3),
            "hip": round(hip_f, 3), "arm": round(arm_f, 3),
            "leg": round(leg_f, 3), "chest_depth": round(chest_depth, 3),
        },
    }


def factor_scores(boxer):
    scores = boxer.latest_scores
    out = {}
    for key, words in FACTORS.items():
        vals = [s.percent_of_intl for s in scores if any(w in s.test.name for w in words)]
        out[key] = clamp(sum(vals) / len(vals)) if vals else 60
    return out


def base_state(boxer):
    f = factor_scores(boxer)
    recent_tests = len(boxer.latest_scores)
    load = clamp(45 + recent_tests * 3)
    core = (f["power"] + f["speed"] + f["endurance"] + f["technique"]) / 4
    recovery = f["recovery"]
    readiness = clamp(0.55 * core + 0.25 * recovery + 0.20 * (100 - load))
    fatigue = clamp(0.55 * (100 - recovery) + 0.45 * load)
    return {
        "power": f["power"], "speed": f["speed"], "endurance": f["endurance"],
        "technique": f["technique"], "recovery": recovery, "load": load,
        "readiness": readiness, "fatigue": fatigue, "core": clamp(core),
        "weight_kg": float(boxer.weight_kg) if boxer.weight_kg else None,
    }


def _level(readiness, fatigue):
    if readiness < 50 or fatigue >= 80:
        return "critical"
    if readiness < 68 or fatigue >= 65:
        return "warning"
    return "ok"


# منابعی که داده را واقعاً از سنسور/دستگاه می‌گیرند (نه تخمین و نه ورود دستی).
REAL_SOURCES = {"ingest", "device", "bluetooth", "health", "healthconnect", "watch", "sensor"}

SOURCE_FA = {
    "simulated": "شبیه‌سازی", "manual": "ورود دستی", "ingest": "سنسور/ساعت",
    "bluetooth": "ضربان‌ساز بلوتوث", "device": "دستگاه", "health": "اپ سلامت",
    "healthconnect": "Health Connect", "watch": "ساعت هوشمند", "sensor": "سنسور",
}


def has_real_data(boxer):
    """آیا عدد واقعی داریم؟ فقط تست ثبت‌شده یا دادهٔ سنسور، نه مقدار پیش‌فرض."""
    try:
        if len(boxer.latest_scores):
            return True
    except Exception:
        pass
    return boxer.twin_snapshots.filter(source__in=REAL_SOURCES).exists()


def _real_metrics(boxer):
    """متریک‌های دستگاه فقط از آخرین دادهٔ سنسوری واقعی خوانده می‌شوند."""
    snap = boxer.twin_snapshots.filter(source__in=REAL_SOURCES).first()
    if not snap:
        return {"resting_hr": None, "hrv": None, "sleep_h": None, "heart_rate": None,
                "max_hr": None, "steps": None, "active_kcal": None, "workout_min": None}
    return {"resting_hr": snap.resting_hr, "hrv": snap.hrv, "sleep_h": snap.sleep_h,
            "heart_rate": snap.heart_rate, "max_hr": snap.max_hr, "steps": snap.steps,
            "active_kcal": snap.active_kcal, "workout_min": snap.workout_min}


def _device_metrics(state):
    """متریک‌های دستگاه تا وقتی سنسور واقعی داده نفرستاده، خالی می‌مانند.

    پیش‌تر اینجا عددهای «به‌نظر منطقی» از روی نمرهٔ آمادگی ساخته می‌شد و
    کاربر آن را دادهٔ واقعی می‌پنداشت؛ حالا هیچ عدد ساختگی تولید نمی‌شود.
    """
    return {
        "resting_hr": None, "hrv": None, "sleep_h": None,
        "heart_rate": None, "max_hr": None, "steps": None,
        "active_kcal": None, "workout_min": None,
    }


def _num(v):
    try:
        if v is None or v == "":
            return None
        return float(v)
    except (TypeError, ValueError):
        return None


def apply_metrics(boxer, metrics):
    """Recompute the twin state from real device signals (watch / Health Connect / Bluetooth)
    on top of the test-based baseline. Missing fields fall back to the model."""
    st = base_state(boxer)
    m = _real_metrics(boxer)
    metrics = metrics or {}
    sleep_h = _num(metrics.get("sleep_h"))
    hrv = _num(metrics.get("hrv"))
    resting_hr = _num(metrics.get("resting_hr"))
    heart_rate = _num(metrics.get("heart_rate"))
    max_hr = _num(metrics.get("max_hr"))
    steps = _num(metrics.get("steps"))
    active_kcal = _num(metrics.get("active_kcal"))
    workout_min = _num(metrics.get("workout_min"))
    weight = _num(metrics.get("weight_kg"))

    sleep_eff = (sleep_h - 7.5) * 6.0 if sleep_h is not None else 0.0
    hrv_eff = (hrv - 62) * 0.25 if hrv is not None else 0.0
    hr_eff = (60 - resting_hr) * 0.3 if resting_hr is not None else 0.0
    workout = workout_min or 0.0
    step_load = min(18.0, (steps or 0.0) / 1000.0 * 2.2)
    kcal_load = min(14.0, (active_kcal or 0.0) / 100.0)
    load = clamp(st["load"] + workout * 0.2 + step_load + kcal_load * 0.5)
    recovery = clamp(st["recovery"] + sleep_eff + hrv_eff + hr_eff - workout * 0.05 - kcal_load * 0.05)
    core = (st["power"] + st["speed"] + st["endurance"] + st["technique"]) / 4
    readiness = clamp(0.55 * core + 0.25 * recovery + 0.20 * (100 - load))
    fatigue = clamp(0.55 * (100 - recovery) + 0.45 * load)
    return {
        "state": {**st, "load": load, "recovery": recovery, "readiness": readiness, "fatigue": fatigue},
        "metrics": {
            "resting_hr": int(resting_hr) if resting_hr is not None else m["resting_hr"],
            "hrv": int(hrv) if hrv is not None else m["hrv"],
            "sleep_h": round(sleep_h, 1) if sleep_h is not None else m["sleep_h"],
            "heart_rate": int(heart_rate) if heart_rate is not None else None,
            "max_hr": int(max_hr) if max_hr is not None else None,
            "steps": int(steps) if steps is not None else None,
            "active_kcal": int(active_kcal) if active_kcal is not None else None,
            "workout_min": int(workout_min) if workout_min is not None else None,
            "weight_kg": weight if weight is not None else (float(boxer.weight_kg) if boxer.weight_kg else None),
        },
    }


def current_twin(boxer):
    snap = boxer.twin_snapshots.first()
    real = has_real_data(boxer)
    if snap:
        if snap.source in REAL_SOURCES:
            real = True
        return {
            "readiness": snap.readiness, "fatigue": snap.fatigue, "load": snap.load,
            "recovery": snap.recovery, "power": snap.power, "speed": snap.speed,
            "endurance": snap.endurance, "technique": snap.technique,
            "weight_kg": float(snap.weight_kg) if snap.weight_kg else None,
            **_real_metrics(boxer),
            "level": snap.level, "level_fa": snap.level_fa,
            "when": snap.created_at, "source": snap.source,
            "has_data": real, "estimated": not real,
            "source_fa": SOURCE_FA.get(snap.source, snap.source),
        }
    st = base_state(boxer)
    m = _real_metrics(boxer)
    lv = _level(st["readiness"], st["fatigue"])
    return {**st, **m, "level": lv,
            "level_fa": {"ok": "پایدار", "warning": "هشدار", "critical": "بحرانی"}[lv],
            "when": None, "source": "تخمین از تست‌ها",
            "has_data": real, "estimated": not real,
            "source_fa": "محاسبه از تست‌های ثبت‌شده" if real else "بدون دادهٔ ثبت‌شده"}


def build_snapshot(boxer, source="simulated", note="", metrics=None, strict=False):
    """strict=True فقط همان شاخص‌هایی را ذخیره می‌کند که واقعاً فرستاده شده‌اند.

    در حالت عادی، شاخص‌های غایب از آخرین وضعیت پر می‌شوند؛ ولی برای دادهٔ واقعی
    (سنسور، بلوتوث، اپ سلامت) این کار عدد ساختگی می‌سازد، پس strict استفاده می‌شود.
    """
    applied = apply_metrics(boxer, metrics)
    st, m = applied["state"], applied["metrics"]
    raw = metrics or {}

    def value(key, cast=None):
        v = _num(raw.get(key)) if strict else m.get(key)
        if v is None:
            return None
        return cast(v) if cast else v

    snap = TwinSnapshot.objects.create(
        boxer=boxer, readiness=st["readiness"], fatigue=st["fatigue"], load=st["load"],
        recovery=st["recovery"], power=st["power"], speed=st["speed"],
        endurance=st["endurance"], technique=st["technique"],
        weight_kg=value("weight_kg") or None, resting_hr=value("resting_hr", int),
        sleep_h=value("sleep_h"), hrv=value("hrv", int),
        heart_rate=value("heart_rate", int), max_hr=value("max_hr", int),
        steps=value("steps", int), active_kcal=value("active_kcal", int),
        workout_min=value("workout_min", int),
        source=source, note=note,
    )
    if metrics:
        dev = boxer.devices.filter(is_connected=True).first()
        if dev:
            dev.last_sync = timezone.now()
            dev.save(update_fields=["last_sync"])
    return snap


def check_alerts(boxer, snap):
    if snap.level == "ok":
        return []
    recent = boxer.alerts.filter(level=snap.level, created_at__gte=timezone.now() - timedelta(hours=6)).exists()
    if recent:
        return []
    title = "🚨 هشدار بحرانی وضعیت ورزشکار" if snap.level == "critical" else "⚠️ هشدار وضعیت ورزشکار"
    body = (f"آمادگی {snap.readiness}٪ · خستگی {snap.fatigue}٪ · ریکاوری {snap.recovery}٪. "
            "لطفاً برنامه و ریکاوری بازبینی شود.")
    tg, wa = notify(boxer, f"{title}\n{boxer}", body)
    if boxer.coach:
        notify_coach(boxer.coach, f"{title} ({boxer})", body)
    alert = Alert.objects.create(boxer=boxer, level=snap.level, title=title, body=body,
                                 sent_telegram=tg, sent_whatsapp=wa)
    return [alert]


def _perf(core, rec, fat):
    return clamp(0.5 * core + 0.3 * rec + 0.2 * (100 - fat))


def _safe_cut_kg(mass, weeks):
    """بی‌خطرترین کاهش وزن ≈ ۱٪ جرم بدن در هفته (استاندارد ورزش رقابتی)."""
    return round(mass * 0.01 * weeks, 1)


def _injury_risk(acwr, fatigue, recovery, sleep_h, cut_excess):
    """ریسک آسیب از نسبت بار حاد به مزمن (ACWR)، خستگی، خواب، ریکاوری و کاهش وزن."""
    risk = 6.0
    risk += max(0.0, acwr - 1.3) * 55.0
    risk += max(0.0, fatigue - 70) * 1.1
    risk += max(0.0, (7.5 - sleep_h)) * 5.0
    risk += max(0.0, (60 - recovery)) * 0.4
    risk += cut_excess * 10.0
    risk = clamp(risk, 2, 95)
    level = "low" if risk < 25 else ("medium" if risk < 50 else "high")
    return risk, level


def simulate(boxer, params):
    """اجرای آزمایش «چه می‌شود اگر» با مدل قوی‌تر.

    شامل نسبت بار حاد به مزمن (ACWR)، خط زمانی روزبه‌روز، ریسک آسیب،
    امنیت کاهش وزن، اعتماد پیش‌بینی و پیشنهادهای عملی.
    """
    cur = current_twin(boxer)

    def pf(key, default=0.0):
        v = _num(params.get(key))
        return default if v is None else v

    sleep = pf("sleep_h", float(cur.get("sleep_h") or 7.5))
    intensity = pf("intensity", 0.0)
    kcal = pf("kcal_delta", 0.0)
    cut = pf("weight_cut", 0.0)
    rest_days = pf("rest_days", 0.0)
    sessions = pf("sessions", 5.0)
    days = int(pf("days", 14))
    days = max(3, min(42, days))

    core = (cur["power"] + cur["speed"] + cur["endurance"] + cur["technique"]) / 4.0
    b_read, b_fat, b_rec, b_load = cur["readiness"], cur["fatigue"], cur["recovery"], cur["load"]

    # --- بار تمرین: نسبت حاد به مزمن (ACWR) ---
    acute = max(0.3, sessions * (1 + intensity / 100.0) - rest_days * 0.5)
    chronic = max(0.3, sessions)
    acwr = round(min(2.6, acute / chronic), 2)

    # --- وضعیت پیش‌بینی‌شده ---
    sleep_effect = (sleep - 7.5) * 6.0
    load2 = clamp(b_load + intensity * 0.35 - rest_days * 4)
    rec2 = clamp(b_rec + sleep_effect + rest_days * 3 - intensity * 0.12 + (kcal / 1000.0) * 4)
    power2 = clamp(cur["power"] - cut * 2.2 + intensity * 0.05)
    speed2 = clamp(cur["speed"] - cut * 1.4 + rest_days * 0.8)
    end2 = clamp(cur["endurance"] + intensity * 0.08 + sleep_effect * 0.3)
    core2 = (power2 + speed2 + end2 + cur["technique"]) / 4.0
    read2 = clamp(0.55 * core2 + 0.25 * rec2 + 0.20 * (100 - load2))
    fat2 = clamp(0.55 * (100 - rec2) + 0.45 * load2)

    # --- امنیت کاهش وزن ---
    mass = cur.get("weight_kg") or (float(boxer.weight_kg) if boxer.weight_kg else 75.0)
    weeks = max(0.5, days / 7.0)
    safe_cut = _safe_cut_kg(mass, weeks)
    cut_excess = round(max(0.0, cut - safe_cut), 1)
    target_weight = round(mass - cut, 1) if cut else round(mass, 1)

    # --- ریسک آسیب ---
    risk, risk_level = _injury_risk(acwr, fat2, rec2, sleep, cut_excess)

    # --- خط زمانی روزبه‌روز ---
    series = []
    for i in range(1, days + 1):
        t = i / float(days)
        over = 8.0 * math.sin(math.pi * t) * min(1.0, intensity / 30.0)
        fat_d = clamp(b_fat + (fat2 - b_fat) * t + over)
        rec_d = clamp(b_rec + (rec2 - b_rec) * t - over * 0.4)
        load_d = clamp(b_load + (load2 - b_load) * t)
        read_d = clamp(0.55 * core2 + 0.25 * rec_d + 0.20 * (100 - load_d))
        series.append({
            "day": i, "readiness": read_d, "fatigue": fat_d,
            "recovery": rec_d, "performance": _perf(core2, rec_d, fat_d),
            "weight_kg": round(mass - cut * t, 1),
        })

    def spark(key):
        n = max(1, len(series) - 1)
        pts = []
        for i, p in enumerate(series):
            x = 4 + i * (292.0 / n)
            y = 66 - (p[key] / 100.0) * 62
            pts.append(f"{x:.0f},{y:.0f}")
        return " ".join(pts)

    current = {
        "readiness": b_read, "fatigue": b_fat, "recovery": b_rec,
        "power": cur["power"], "speed": cur["speed"], "endurance": cur["endurance"],
        "performance": _perf(core, b_rec, b_fat), "weight_kg": round(mass, 1),
    }
    projected = {
        "readiness": read2, "fatigue": fat2, "recovery": rec2,
        "power": power2, "speed": speed2, "endurance": end2,
        "performance": _perf(core2, rec2, fat2), "weight_kg": target_weight,
    }
    delta = {k: round(projected[k] - current[k], 1)
             for k in ("readiness", "fatigue", "recovery", "performance")}

    # --- اعتماد پیش‌بینی: دادهٔ واقعی بیشتر یعنی اعتماد بالاتر ---
    real_n = sum(1 for k in ("heart_rate", "steps", "active_kcal", "workout_min")
                 if cur.get(k) is not None)
    confidence = round(min(0.95, 0.5 + real_n * 0.1 +
                           (0.1 if cur.get("source") not in (None, "simulated", "تخمین از تست‌ها") else 0)), 2)

    # --- حکم و پیشنهادها ---
    if risk_level == "high" or delta["performance"] < -2:
        verdict = "این سناریو پرخطر است؛ ریسک آسیب و افت عملکرد بالا می‌رود."
    elif delta["performance"] > 2 and fat2 < 75 and risk_level != "high":
        verdict = "این سناریو وضعیت را بهبود می‌دهد."
    else:
        verdict = "تغییر چشمگیر نیست؛ وضعیت تقریباً ثابت می‌ماند."

    recs = []
    if sleep < 7:
        recs.append("خواب را به ۷.۵ تا ۹ ساعت برسان؛ کوتاهی خواب ریکاوری و ریسک آسیب را بدتر می‌کند.")
    if acwr > 1.4:
        recs.append("نسبت بار تمرین بالاست؛ یک هفتهٔ کاهش شدت (دیلود) بگذار تا ACWR به زیر ۱.۳ برگردد.")
    if fat2 >= 75:
        recs.append("خستگی زیاد است؛ حداقل یک روز ریکاوری فعال و ماساژ اضافه کن.")
    if cut_excess > 0:
        recs.append(f"کاهش وزن تند است؛ در این بازه حداکثر {safe_cut} کیلوگرم بی‌خطر است. آب و الکترولیت را کنترل کن.")
    if kcal < -400:
        recs.append("کسری کالری زیاد است؛ انرژی تمرین و قدرت افت می‌کند. کسری را به حدود ۳۰۰ کالری برسان.")
    if intensity > 25 and rec2 < 60:
        recs.append("شدت را بالا برده‌ای ولی ریکاوری پایین است؛ شدت را پله‌ای زیاد کن.")
    if not recs:
        recs.append("وضعیت متعادل است؛ همین روند را حفظ کن و هر هفته پایش کن.")

    return {
        "current": current, "projected": projected, "delta": delta,
        "verdict": verdict, "level": _level(read2, fat2),
        "risk": risk, "risk_level": risk_level, "acwr": acwr,
        "safe_cut_kg": safe_cut, "cut_excess_kg": cut_excess,
        "weight_safety": "ok" if cut_excess <= 0 else "risky",
        "confidence": confidence, "days": days,
        "recommendations": recs,
        "series": series,
        "spark": {"readiness": spark("readiness"), "fatigue": spark("fatigue")},
    }


def run_scan(boxers):
    created = []
    for boxer in boxers:
        snap = build_snapshot(boxer, source="scan", note="بازبینی دوره‌ای مربی")
        created.extend(check_alerts(boxer, snap))
    return created
