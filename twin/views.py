"""Views for the digital twin, devices, channel links and alerts."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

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
    }
    return render(request, "pages/lab.html", ctx)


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
