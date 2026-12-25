"""Research-grade body mesh with NAVER Anny (Apache-2.0, free, local).

Anny is a differentiable parametric human model (NAVER Labs, 2025). We solve
its height and weight phenotypes to the athlete's real numbers, take muscle
from FFMI, age/sex from the profile and the waist measurement when present,
and cache the resulting GLB per athlete. Generation runs in a short-lived
subprocess so the PyTorch model is unloaded right after.
"""
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

from django.conf import settings

_AVAILABLE = None


def available():
    global _AVAILABLE
    if _AVAILABLE is None:
        try:
            _AVAILABLE = bool(importlib.util.find_spec("anny") and importlib.util.find_spec("torch"))
        except Exception:
            _AVAILABLE = False
    return _AVAILABLE


def cache_key(boxer):
    """شناسهٔ وضعیت اندازه‌ها؛ با هر تغییر، mesh تازه ساخته می‌شود."""
    return _cache_key(boxer)


def reset(boxer):
    """حذف mesh کش‌شده تا با اندازه‌های تازه بازساخته شود."""
    removed = 0
    folder = Path(settings.MEDIA_ROOT) / "twin"
    for old in folder.glob(f"anny_{boxer.id}_*"):
        try:
            old.unlink()
            removed += 1
        except OSError:
            pass
    return removed


def worker_env():
    """محیط اجرای worker: پوشهٔ کش مدل باید داخل media و قابل‌نوشتن سرویس باشد.

    سرویس با کاربر www-data اجرا می‌شود و HOME آن /var/www است؛ پیش‌تر Anny
    می‌خواست کش مدل را در /var/www/.cache بسازد و با خطای دسترسی شکست می‌خورد
    (به همین دلیل شکل پژوهشی فقط در آزمایش دستی دیده می‌شد).
    """
    home = Path(settings.MEDIA_ROOT) / "anny-home"
    cache = home / ".cache"
    for sub in ("", "torch", "huggingface", "mpl", "anny"):
        (cache / sub).mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["HOME"] = str(home)
    env["XDG_CACHE_HOME"] = str(cache)
    env["TORCH_HOME"] = str(cache / "torch")
    env["HF_HOME"] = str(cache / "huggingface")
    env["MPLCONFIGDIR"] = str(cache / "mpl")
    return env


def _cache_key(boxer):
    parts = [
        boxer.height_cm or 178, str(boxer.weight_kg or 76), getattr(boxer, "sex", "male"),
        boxer.birth_date.isoformat() if boxer.birth_date else "",
        boxer.waist_cm or "", boxer.neck_cm or "", boxer.hip_cm or "",
        boxer.bicep_cm or "", boxer.thigh_cm or "",
    ]
    return hashlib.sha1("|".join(str(p) for p in parts).encode()).hexdigest()[:12]


def paths(boxer):
    folder = Path(settings.MEDIA_ROOT) / "twin"
    folder.mkdir(parents=True, exist_ok=True)
    key = _cache_key(boxer)
    return folder / f"anny_{boxer.id}_{key}.glb", folder / f"anny_{boxer.id}_{key}.json"


def ensure(boxer):
    """Return (glb_path, meta_path), generating them once per input state."""
    glb, meta = paths(boxer)
    if glb.exists() and meta.exists() and glb.stat().st_size > 1000:
        return glb, meta

    from . import services
    comp = services.body_composition(boxer)
    payload = {
        "height_cm": float(boxer.height_cm or 178),
        "weight_kg": float(boxer.weight_kg or 76),
        "sex": getattr(boxer, "sex", "male"),
        "age": comp.get("age", 30),
        "ffmi": comp.get("ffmi", 19.5),
        "waist_cm": float(boxer.waist_cm or 0),
        "out_glb": str(glb),
        "out_json": str(meta),
    }
    incoming = glb.with_suffix(".in.json")
    incoming.write_text(json.dumps(payload), encoding="utf-8")
    worker = Path(__file__).with_name("anny_worker.py")
    try:
        res = subprocess.run([sys.executable, str(worker), str(incoming)],
                             capture_output=True, text=True, timeout=600,
                             env=worker_env(), cwd=str(Path(settings.BASE_DIR)))
    finally:
        incoming.unlink(missing_ok=True)
    if res.returncode != 0 or not glb.exists() or not meta.exists():
        try:
            (Path(settings.MEDIA_ROOT) / "twin" / "worker.log").write_text(
                (res.stderr or res.stdout or "")[-4000:], encoding="utf-8")
        except Exception:
            pass
        raise RuntimeError("anny worker failed: " + (res.stderr or "")[-300:])

    for old in glb.parent.glob(f"anny_{boxer.id}_*"):
        if old.name not in (glb.name, meta.name):
            try:
                old.unlink()
            except OSError:
                pass
    return glb, meta
