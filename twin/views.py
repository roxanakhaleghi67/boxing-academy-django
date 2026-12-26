"""Views for the digital twin, devices, channel links and alerts."""
import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from accounts.models import BoxerProfile
from . import services
from .models import Alert, ChannelLink, Device, ExternalProfile, WhatIfScenario


def _boxer(user):
    return getattr(user, "boxer", None)


@login_required
def lab(request):
    boxer = _boxer(request.user)
    if not boxer:
        return redirect("dashboard")
    scenario = None
    sid = request.session.get("last_scenario")
    if sid:
        scenario = WhatIfScenario.objects.filter(pk=sid, boxer=boxer).first()
    ctx = {
        "boxer": boxer,
        "twin": services.current_twin(boxer),
        "scenario": scenario,
        "scenarios": boxer.scenarios.all()[:6],
        "devices": boxer.devices.all(),
        "channels": boxer.channel_links.all(),
        "profiles": boxer.external_profiles.all(),
        "alerts": boxer.alerts.all()[:8],
        "unread": boxer.alerts.filter(is_read=False).count(),
        "platforms": ExternalProfile.Platform.choices,
        "device_kinds": Device.Kind.choices,
        "face_url": boxer.face_photo.url if boxer.face_photo else "",
        "body_url": boxer.body_photo.url if boxer.body_photo else "",
        "ingest_token": boxer.ensure_ingest_token(),
        "ingest_url": request.build_absolute_uri("/twin/ingest/"),
    }
    try:
        from . import anny_mesh as _anny
        anny_ok = _anny.available()
    except Exception:
        anny_ok = False
    # کلید اندازه‌ها داخل آدرس می‌آید تا مرورگر شکل قدیمی کش‌شده را نشان ندهد
    try:
        from . import anny_mesh as _am
        mesh_key = _am.cache_key(boxer) if anny_ok else ""
    except Exception:
        mesh_key = ""
    ctx["mesh_key"] = mesh_key
    ctx["anny_url"] = (reverse("twin_mesh") + "?k=" + mesh_key) if anny_ok else ""
    ctx["anny_joints_url"] = (reverse("twin_joints") + "?k=" + mesh_key) if anny_ok else ""
    ctx["missing_core"] = not (boxer.height_cm and boxer.weight_kg)
    ctx["health_import"] = request.session.pop("health_import", None)
    body = services.body_composition(boxer)
    ctx["body"] = body
    ctx["body_json"] = json.dumps(body["factors"])
    ctx["body_all_json"] = json.dumps(body)
    ctx["sex_choices"] = BoxerProfile.Sex.choices
    # نقاط آسیب: از دادهٔ واقعی ورزشکار ساخته می‌شود (نه نمونهٔ ساختگی)
    try:
        from . import injuries as _inj
        inj = _inj.injury_map(boxer, ctx["twin"], body)
        pain_choices = list(_inj.REGION_FA.items())
    except Exception:
        inj = {"points": [], "basis": [], "missing": [], "flagged": [], "note": ""}
        pain_choices = []
    ctx["injuries"] = inj
    ctx["injuries_json"] = json.dumps(inj["points"])
    ctx["pain_choices"] = pain_choices
    # لایه‌های آناتومی واقعی (Z-Anatomy، CC BY-SA 4.0) به‌صورت مرجع، جدا از شکل ورزشکار
    anatomy_urls = {}
    try:
        from . import anatomy as _anat
        if _anat.available():
            anatomy_urls = {name: reverse("twin_anatomy", args=[name]) for name in _anat.LAYERS}
            ctx["anatomy_attribution"] = _anat.ATTRIBUTION
            ctx["anatomy_licence"] = _anat.LICENCE
            ctx["anatomy_source"] = _anat.REPO
    except Exception:
        anatomy_urls = {}
    ctx["anatomy_json"] = json.dumps(anatomy_urls)
    ctx["anatomy_ok"] = bool(anatomy_urls)
    return render(request, "pages/lab.html", ctx)


@login_required
@require_POST
def body_pain(request):
    """ذخیرهٔ نقاط دردی که خود ورزشکار گزارش می‌کند (تنها منبع واقعی نقاط آسیب)."""
    boxer = _boxer(request.user)
    if not boxer:
        return redirect("dashboard")
    from . import injuries as _inj
    picked = request.POST.getlist("region")
    clean = [r for r in picked if r in _inj.REGION_FA]
    boxer.pain_points = ",".join(clean)
    boxer.save(update_fields=["pain_points"])
    if clean:
        messages.success(request, "ثبت شد: " + "، ".join(_inj.REGION_FA[r] for r in clean) + ".")
    else:
        messages.info(request, "نقاط درد پاک شد.")
    return redirect("lab")


@login_required
def anatomy_layer(request, layer):
    """یک لایهٔ آناتومی واقعی (Z-Anatomy، CC BY-SA 4.0) را می‌فرستد.

    این مدل مرجع است، نه شکل ورزشکار؛ ارتفاع کل بدن با قد ورزشکار مقیاس می‌شود.
    """
    from . import anatomy as anat
    if layer not in anat.LAYERS:
        raise Http404("unknown layer")
    try:
        path, _meta = anat.build(layer)
    except Exception:
        raise Http404("anatomy layer unavailable")
    resp = FileResponse(open(path, "rb"), content_type="model/gltf-binary")
    resp["Cache-Control"] = "private, max-age=604800"
    return resp


@login_required
@require_POST
def body_measure(request):
    """ذخیرهٔ اندازه‌های دور بدن و جنسیت برای شکل واقعی‌تر دوقلو."""
    boxer = _boxer(request.user)
    if not boxer:
        return redirect("dashboard")
    fields = []
    for name, lo, hi in (("height_cm", 90, 250), ("weight_kg", 25, 250)):
        raw = (request.POST.get(name) or "").strip()
        if raw == "":
            continue
        try:
            value = max(lo, min(hi, int(float(raw))))
        except ValueError:
            continue
        setattr(boxer, name, value)
        fields.append(name)
    year = (request.POST.get("birth_year") or "").strip()
    if year:
        try:
            y = int(year)
            if 1900 <= y <= 2020:
                boxer.birth_date = boxer.birth_date.replace(year=y) if boxer.birth_date else timezone.now().date().replace(year=y, month=1, day=1)
                fields.append("birth_date")
        except (ValueError, TypeError):
            pass
    sex = request.POST.get("sex")
    if sex in dict(BoxerProfile.Sex.choices):
        boxer.sex = sex
        fields.append("sex")
    for name in ("neck_cm", "chest_cm", "waist_cm", "hip_cm", "bicep_cm", "thigh_cm"):
        raw = (request.POST.get(name) or "").strip()
        if raw == "":
            continue
        try:
            value = max(0, min(200, int(float(raw))))
        except ValueError:
            continue
        setattr(boxer, name, value or None)
        fields.append(name)
    if fields:
        boxer.save(update_fields=fields)
        from . import anny_mesh as am
        am.reset(boxer)   # شکل با اندازه‌های تازه بازساخته می‌شود
        messages.success(request, "اندازه‌ها ذخیره شد و شکل دوقلو با همین عددها بازسازی شد.")
    return redirect("lab")


@login_required
@require_POST
def mesh_reset(request):
    """بازسازی دستی شکل سه‌بعدی از اندازه‌های فعلی."""
    boxer = _boxer(request.user)
    if not boxer:
        return redirect("dashboard")
    from . import anny_mesh as am
    removed = am.reset(boxer)
    if boxer.height_cm and boxer.weight_kg:
        messages.success(request, f"شکل دوقلو از اندازه‌های تو بازسازی می‌شود ({removed} فایل قدیمی پاک شد). صفحه را تازه کن.")
    else:
        messages.warning(request, "قد و وزن ثبت نشده است؛ تا آن‌ها را وارد نکنی شکل با مدل پیش‌فرض ساخته می‌شود.")
    return redirect("lab")


@login_required
@require_POST
def photo_upload(request):
    """بازسازی سه‌بعدی چهره فعلاً برداشته شده؛ این مسیر فقط برای سازگاری می‌ماند."""
    messages.info(request, "بازسازی سه‌بعدی چهره فعلاً در دسترس نیست و برداشته شده است.")
    return redirect("lab")


def _photo_upload_disabled(request):
    """(غیرفعال) آپلود عکس چهره؛ برای برگرداندن قابلیت در آینده نگه داشته شده."""
    boxer = _boxer(request.user)
    if not boxer:
        return redirect("dashboard")
    face = request.FILES.get("face_photo")
    body = request.FILES.get("body_photo")
    fields = []
    if face:
        boxer.face_photo = face
        fields.append("face_photo")
    if body:
        boxer.body_photo = body
        fields.append("body_photo")
    if fields:
        boxer.save(update_fields=fields)
        messages.success(request, "عکس ثبت شد؛ همان عکس به‌شکل تقریبی روی سر مدل می‌نشیند (بازسازی سه‌بعدی چهره نیست).")
    else:
        messages.error(request, "عکسی انتخاب نشد.")
    return redirect("lab")


@login_required
def refresh(request):
    if request.method != "POST":
        return redirect("lab")
    boxer = _boxer(request.user)
    if not boxer:
        return redirect("dashboard")
    services.build_snapshot(boxer, source="manual")
    messages.success(request, "وضعیت دوقلوی دیجیتال به‌روزرسانی شد.")
    return redirect("lab")


@login_required
def simulate_view(request):
    if request.method != "POST":
        return redirect("lab")
    boxer = _boxer(request.user)
    if not boxer:
        return redirect("dashboard")
    params = {
        "sleep_h": request.POST.get("sleep_h") or 7.5,
        "intensity": request.POST.get("intensity") or 0,
        "kcal_delta": request.POST.get("kcal_delta") or 0,
        "weight_cut": request.POST.get("weight_cut") or 0,
        "rest_days": request.POST.get("rest_days") or 0,
        "sessions": request.POST.get("sessions") or 5,
        "days": request.POST.get("days") or 14,
    }
    result = services.simulate(boxer, params)
    name = request.POST.get("name") or "سناریوی بدون نام"
    sc = WhatIfScenario.objects.create(boxer=boxer, name=name, params=params, result=result)
    request.session["last_scenario"] = sc.pk
    if result["level"] == "critical":
        services.check_alerts(boxer, services.build_snapshot(boxer, source="what-if", note=name))
    return redirect("lab")


@login_required
def device_add(request):
    boxer = _boxer(request.user)
    if request.method == "POST" and boxer:
        Device.objects.create(
            boxer=boxer,
            kind=request.POST.get("kind") or Device.Kind.PHONE,
            name=request.POST.get("name") or "دستگاه من",
            provider=request.POST.get("provider", ""),
            is_connected=True,
            battery_pct=88,
            last_sync=timezone.now(),
        )
        messages.success(request, "دستگاه وصل شد و از این پس وضعیت زنده به دوقلوی دیجیتال می‌رسد.")
    return redirect("lab")


@login_required
def device_toggle(request, pk):
    boxer = _boxer(request.user)
    dev = get_object_or_404(Device, pk=pk, boxer=boxer) if boxer else None
    if dev and request.method == "POST":
        dev.is_connected = not dev.is_connected
        dev.last_sync = timezone.now() if dev.is_connected else dev.last_sync
        dev.save()
    return redirect("lab")


@login_required
def device_delete(request, pk):
    boxer = _boxer(request.user)
    if boxer and request.method == "POST":
        Device.objects.filter(pk=pk, boxer=boxer).delete()
    return redirect("lab")


@login_required
def channel_start(request):
    boxer = _boxer(request.user)
    if request.method == "POST" and boxer:
        channel = request.POST.get("channel")
        if channel in dict(ChannelLink.Channel.choices):
            import secrets
            link, _ = ChannelLink.objects.get_or_create(boxer=boxer, channel=channel)
            if not link.code:
                link.code = secrets.token_hex(3).upper()
            link.handle = request.POST.get("handle", link.handle)
            link.save()
            messages.success(request, "کد اتصال ساخته شد؛ آن را در ربات بفرست.")
    return redirect("lab")


@login_required
def channel_verify(request, pk):
    """Demo shortcut: mark a channel verified without a live bot."""
    boxer = _boxer(request.user)
    link = get_object_or_404(ChannelLink, pk=pk, boxer=boxer) if boxer else None
    if link and request.method == "POST":
        link.is_verified = True
        link.external_id = link.external_id or f"demo-{link.boxer_id}-{link.channel}"
        link.verified_at = timezone.now()
        link.save()
        messages.success(request, f"{link.get_channel_display()} با پروفایل تو وصل شد.")
    return redirect("lab")


@login_required
def channel_delete(request, pk):
    boxer = _boxer(request.user)
    if boxer and request.method == "POST":
        ChannelLink.objects.filter(pk=pk, boxer=boxer).delete()
    return redirect("lab")


@login_required
def external_add(request):
    boxer = _boxer(request.user)
    if request.method == "POST" and boxer:
        url = request.POST.get("url", "").strip()
        if url:
            ExternalProfile.objects.create(
                boxer=boxer, platform=request.POST.get("platform") or ExternalProfile.Platform.OTHER,
                title=request.POST.get("title", ""), url=url, is_verified=True)
            messages.success(request, "پروفایل بیرونی به پروفایل تو وصل شد.")
    return redirect("lab")


@login_required
def external_delete(request, pk):
    boxer = _boxer(request.user)
    if boxer and request.method == "POST":
        ExternalProfile.objects.filter(pk=pk, boxer=boxer).delete()
    return redirect("lab")


@login_required
def alerts_read(request):
    boxer = _boxer(request.user)
    if boxer:
        boxer.alerts.filter(is_read=False).update(is_read=True)
    return redirect("lab")


@login_required
def coach_lab(request):
    if not request.user.is_coach:
        return redirect("lab")
    boxers = BoxerProfile.objects.select_related("user").order_by("-joined_at")
    rows = [{"boxer": b, "twin": services.current_twin(b), "alerts": b.alerts.filter(is_read=False).count()} for b in boxers]
    ctx = {"rows": rows, "recent_alerts": Alert.objects.select_related("boxer__user")[:12]}
    return render(request, "pages/coach_lab.html", ctx)


@login_required
def scan(request):
    if request.method != "POST" or not request.user.is_coach:
        return redirect("lab")
    created = services.run_scan(BoxerProfile.objects.all())
    messages.success(request, f"بازبینی انجام شد؛ {len(created)} هشدار تازه ساخته شد.")
    return redirect("coach_lab")


_METRIC_RANGES = {
    "resting_hr": (25, 220), "heart_rate": (25, 250), "max_hr": (40, 235),
    "hrv": (5, 400), "sleep_h": (0, 24), "weight_kg": (25, 300),
    "steps": (0, 200000), "active_kcal": (0, 20000), "workout_min": (0, 600),
}


def _clean_metrics(data):
    out = {}
    for key, (lo, hi) in _METRIC_RANGES.items():
        v = data.get(key)
        if v is None and key == "heart_rate":
            v = data.get("hr")
        num = services._num(v)
        if num is not None and lo <= num <= hi:
            out[key] = num
    return out


@login_required
@require_POST
def health_import(request):
    """وارد کردن فایل خروجی اپ سلامت (Apple Health / Health Connect / Google Fit / Garmin)."""
    from . import health

    boxer = _boxer(request.user)
    if not boxer:
        return redirect("dashboard")
    f = request.FILES.get("file")
    if not f:
        messages.error(request, "فایلی انتخاب نشد.")
        return redirect("lab")
    if f.size > 80 * 1024 * 1024:
        messages.error(request, "فایل بزرگ‌تر از ۸۰ مگابایت است؛ خروجی کوچک‌تری بگیر.")
        return redirect("lab")
    raw = f.read()
    try:
        parsed, skipped, kind = health.detect_and_parse(f.name, raw)
    except Exception as exc:
        messages.error(request, f"فایل خوانده نشد ({type(exc).__name__}). قالب فایل را بررسی کن.")
        return redirect("lab")
    days = parsed.get("days") or {}
    if not days:
        messages.error(
            request,
            "در این فایل هیچ دادهٔ شناخته‌شده‌ای پیدا نشد. ستون‌های لازم: date و یکی از "
            "resting_hr / hrv / sleep_h / steps / active_kcal / workout_min / weight_kg.",
        )
        return redirect("lab")
    created = health.save_snapshots(boxer, parsed)
    counts = parsed.get("counts") or {}
    found = "، ".join(f"{health.METRIC_FA.get(k, k)} ({v} روز)" for k, v in counts.items())
    request.session["health_import"] = {
        "kind": kind, "days": created, "first": min(days), "last": max(days),
        "found": found, "skipped": skipped,
    }
    messages.success(
        request,
        f"{created} روز دادهٔ واقعی از فایل {kind} ثبت شد ({min(days)} تا {max(days)}). {found}",
    )
    return redirect("lab")


@csrf_exempt
def ingest(request):
    """Real device intake: a watch / Health Connect / Bluetooth / phone shortcut posts a reading.

    Auth: per-athlete token in the JSON body, query string, X-Twin-Token header, or Bearer token.
    Example JSON: {"token":"…","resting_hr":54,"hrv":62,"sleep_h":7.8,"steps":8200}
    GET example: /twin/ingest/?token=…&steps=8200&sleep_h=7.8
    """
    if request.method not in ("GET", "POST"):
        return JsonResponse({"ok": False, "error": "method_not_allowed"}, status=405)
    data = {}
    if request.method == "POST":
        ctype = (request.content_type or "").lower()
        if "json" in ctype:
            try:
                import json
                data = json.loads(request.body.decode("utf-8") or "{}")
            except Exception:
                return JsonResponse({"ok": False, "error": "bad_json"}, status=400)
        elif request.POST:
            data = {k: v for k, v in request.POST.items()}
        else:
            try:
                from urllib.parse import parse_qs
                raw = request.body.decode("utf-8")
                data = {k: v[0] for k, v in parse_qs(raw).items()}
            except Exception:
                data = {}
    for k, v in request.GET.items():
        data.setdefault(k, v)

    token = (request.headers.get("X-Twin-Token") or "").strip()
    auth = request.headers.get("Authorization") or ""
    if not token and auth.lower().startswith("bearer "):
        token = auth.split(" ", 1)[1].strip()
    token = token or str(data.get("token") or "").strip()
    if not token:
        return JsonResponse({"ok": False, "error": "missing_token"}, status=403)
    boxer = BoxerProfile.objects.filter(ingest_token=token).first()
    if not boxer:
        return JsonResponse({"ok": False, "error": "invalid_token"}, status=403)

    metrics = _clean_metrics(data)
    if not metrics:
        return JsonResponse({"ok": False, "error": "no_readings"}, status=400)
    snap = services.build_snapshot(boxer, source=str(data.get("source") or "device")[:38],
                                   note=str(data.get("note") or "")[:150], metrics=metrics,
                                   strict=True)
    services.check_alerts(boxer, snap)
    return JsonResponse({
        "ok": True, "source": snap.source, "readiness": snap.readiness,
        "fatigue": snap.fatigue, "recovery": snap.recovery, "level": snap.level,
        "applied": metrics,
    })


@csrf_exempt
def telegram_webhook(request):
    """Telegram bot entry point: an athlete sends the link code to connect, or asks the assistant."""
    if request.method != "POST":
        return JsonResponse({"ok": True})
    try:
        import json
        update = json.loads(request.body.decode("utf-8"))
    except Exception:
        return JsonResponse({"ok": True})
    msg = update.get("message") or update.get("edited_message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    text = (msg.get("text") or "").strip()
    if not chat_id or not text:
        return JsonResponse({"ok": True})
    code = text.split()[-1].upper()
    link = ChannelLink.objects.filter(code=code, channel=ChannelLink.Channel.TELEGRAM).first()
    if link:
        link.external_id = str(chat_id)
        link.is_verified = True
        link.verified_at = timezone.now()
        link.save()
        from .integrations import send_telegram
        send_telegram(chat_id, "✅ اتصال انجام شد. از این پس وضعیت و هشدارهای تو همین‌جا می‌آید.")
        return JsonResponse({"ok": True})
    from chat.engine import answer
    from .integrations import send_telegram
    if link is None:
        reply = answer(text) if any(c.isalpha() for c in text) else "سلام! کد اتصال را بفرست یا سؤالت را بنویس."
        send_telegram(chat_id, reply)
    return JsonResponse({"ok": True})


# --- research-grade body mesh (NAVER Anny, generated on demand) ---------------

@login_required
def anny_mesh(request):
    """Return the athlete's Anny body mesh as a binary glTF (cached on disk)."""
    boxer = _boxer(request.user)
    if not boxer:
        raise Http404("no athlete profile")
    from . import anny_mesh as am
    if not am.available():
        raise Http404("anny is not installed")
    try:
        glb, _ = am.ensure(boxer)
    except Exception:
        return JsonResponse({"error": "mesh_unavailable"}, status=503)
    resp = FileResponse(open(glb, "rb"), content_type="model/gltf-binary")
    # آدرس با کلید اندازه‌ها می‌آید؛ کش مرورگر نباید شکل قدیمی را نگه دارد.
    resp["Cache-Control"] = "private, no-store"
    return resp


@login_required
def anny_joints(request):
    """Joint positions + solved body stats for the Anny mesh."""
    boxer = _boxer(request.user)
    if not boxer:
        raise Http404("no athlete profile")
    from . import anny_mesh as am
    if not am.available():
        raise Http404("anny is not installed")
    try:
        _, meta = am.ensure(boxer)
    except Exception:
        return JsonResponse({"error": "mesh_unavailable"}, status=503)
    return JsonResponse(json.loads(meta.read_text(encoding="utf-8")))
