"""Digital-twin engine.

Builds an athlete's live state from their test scores, runs what-if experiments,
and raises site/Telegram/WhatsApp alerts when the state nears a critical zone.
All maths here is deterministic sample modelling, not a medical device.
"""
from datetime import timedelta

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


def _device_metrics(state):
    """Plausible live metrics (replace with real phone/watch data in production)."""
    return {
        "resting_hr": clamp(52 + (100 - state["readiness"]) * 0.25, 40, 110),
        "hrv": clamp(62 + (state["recovery"] - 60) * 0.5, 20, 120),
        "sleep_h": round(7.5 + (state["recovery"] - 60) / 28.0, 1),
    }


def current_twin(boxer):
    snap = boxer.twin_snapshots.first()
    if snap:
        return {
            "readiness": snap.readiness, "fatigue": snap.fatigue, "load": snap.load,
            "recovery": snap.recovery, "power": snap.power, "speed": snap.speed,
            "endurance": snap.endurance, "technique": snap.technique,
            "weight_kg": float(snap.weight_kg) if snap.weight_kg else None,
            "resting_hr": snap.resting_hr, "sleep_h": snap.sleep_h, "hrv": snap.hrv,
            "level": snap.level, "level_fa": snap.level_fa,
            "when": snap.created_at, "source": snap.source,
        }
    st = base_state(boxer)
    m = _device_metrics(st)
    return {**st, **m, "level": _level(st["readiness"], st["fatigue"]),
            "level_fa": {"ok": "پایدار", "warning": "هشدار", "critical": "بحرانی"}[_level(st["readiness"], st["fatigue"])],
            "when": None, "source": "تخمین از تست‌ها"}


def build_snapshot(boxer, source="simulated", note=""):
    st = base_state(boxer)
    m = _device_metrics(st)
    snap = TwinSnapshot.objects.create(
        boxer=boxer, readiness=st["readiness"], fatigue=st["fatigue"], load=st["load"],
        recovery=st["recovery"], power=st["power"], speed=st["speed"],
        endurance=st["endurance"], technique=st["technique"],
        weight_kg=boxer.weight_kg or None, resting_hr=m["resting_hr"],
        sleep_h=m["sleep_h"], hrv=m["hrv"], source=source, note=note,
    )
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


def simulate(boxer, params):
    """Run a what-if experiment and return current vs projected state."""
    b = base_state(boxer)
    sleep = float(params.get("sleep_h") or 7.5)
    intensity = float(params.get("intensity") or 0)
    kcal = float(params.get("kcal_delta") or 0)
    cut = float(params.get("weight_cut") or 0)
    rest_days = float(params.get("rest_days") or 0)

    sleep_effect = (sleep - 7.5) * 6.0
    load2 = clamp(b["load"] + intensity * 0.35 - rest_days * 4)
    recovery2 = clamp(b["recovery"] + sleep_effect + rest_days * 3 - intensity * 0.12 + (kcal / 1000) * 4)
    power2 = clamp(b["power"] - cut * 2.2 + intensity * 0.05)
    speed2 = clamp(b["speed"] - cut * 1.4 + rest_days * 0.8)
    endurance2 = clamp(b["endurance"] + intensity * 0.08 + sleep_effect * 0.3)
    core2 = (power2 + speed2 + endurance2 + b["technique"]) / 4
    readiness2 = clamp(0.55 * core2 + 0.25 * recovery2 + 0.20 * (100 - load2))
    fatigue2 = clamp(0.55 * (100 - recovery2) + 0.45 * load2)

    def perf(core, rec, fat):
        return clamp(0.5 * core + 0.3 * rec + 0.2 * (100 - fat))

    current = {
        "readiness": b["readiness"], "fatigue": b["fatigue"], "recovery": b["recovery"],
        "power": b["power"], "speed": b["speed"], "endurance": b["endurance"],
        "performance": perf(b["core"], b["recovery"], b["fatigue"]),
        "weight_kg": b["weight_kg"],
    }
    projected = {
        "readiness": readiness2, "fatigue": fatigue2, "recovery": recovery2,
        "power": power2, "speed": speed2, "endurance": endurance2,
        "performance": perf(core2, recovery2, fatigue2),
        "weight_kg": round((b["weight_kg"] or 0) - cut, 1) if b["weight_kg"] else None,
    }
    delta = {k: round(projected[k] - current[k], 1) for k in ("readiness", "fatigue", "recovery", "performance")}
    if delta["performance"] > 2 and projected["fatigue"] < 75:
        verdict = "این سناریو وضعیت را بهتر می‌کند."
    elif delta["performance"] < -2 or projected["fatigue"] >= 80:
        verdict = "این سناریو خطرناک است؛ ریسک خستگی زیاد و افت عملکرد."
    else:
        verdict = "تغییر چشمگیر نیست؛ وضعیت تقریباً ثابت می‌ماند."
    return {"current": current, "projected": projected, "delta": delta, "verdict": verdict,
            "level": _level(readiness2, fatigue2)}


def run_scan(boxers):
    created = []
    for boxer in boxers:
        snap = build_snapshot(boxer, source="scan", note="بازبینی دوره‌ای مربی")
        created.extend(check_alerts(boxer, snap))
    return created
