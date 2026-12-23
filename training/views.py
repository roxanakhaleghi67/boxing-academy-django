"""Coach-centric plan flow.

An AI draft is generated (coach only), the coach writes a comment and can
regenerate, and only an approved plan becomes visible to the athlete.
"""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from accounts.models import BoxerProfile
from .models import TrainingPlan, NutritionPlan
from .services import generate_plans

APPROVED = TrainingPlan.Status.APPROVED
DRAFT = TrainingPlan.Status.AI


def _boxer(user):
    return getattr(user, "boxer", None)


@login_required
def plans(request):
    """Athlete view: only plans the coach has approved."""
    boxer = _boxer(request.user)
    if request.user.is_coach and not boxer:
        return redirect("coach_console")
    ctx = {
        "boxer": boxer,
        "training": TrainingPlan.objects.filter(boxer=boxer, status=APPROVED).first() if boxer else None,
        "nutrition": NutritionPlan.objects.filter(boxer=boxer, status=APPROVED).first() if boxer else None,
        "history": TrainingPlan.objects.filter(boxer=boxer, status=APPROVED)[:8] if boxer else [],
        "pending": (
            TrainingPlan.objects.filter(boxer=boxer, status=DRAFT).exists()
            or NutritionPlan.objects.filter(boxer=boxer, status=DRAFT).exists()
        ) if boxer else False,
    }
    return render(request, "pages/plans.html", ctx)


@login_required
def coach_console(request):
    if not request.user.is_coach:
        return redirect("plans")
    boxers = BoxerProfile.objects.select_related("user", "current_term", "coach").order_by("-joined_at")
    ctx = {
        "boxers": boxers,
        "pending_count": TrainingPlan.objects.filter(status=DRAFT).count()
        + NutritionPlan.objects.filter(status=DRAFT).count(),
    }
    return render(request, "pages/coach_console.html", ctx)


@login_required
def coach_boxer(request, boxer_id):
    if not request.user.is_coach:
        return redirect("plans")
    boxer = get_object_or_404(BoxerProfile, pk=boxer_id)
    ctx = {
        "boxer": boxer,
        "training_drafts": boxer.training_plans.filter(status=DRAFT),
        "training_approved": boxer.training_plans.filter(status=APPROVED)[:6],
        "nutrition_drafts": boxer.nutrition_plans.filter(status=DRAFT),
        "nutrition_approved": boxer.nutrition_plans.filter(status=APPROVED)[:6],
    }
    return render(request, "pages/coach_boxer.html", ctx)


@login_required
def generate(request, boxer_id=None):
    if request.method != "POST" or not request.user.is_coach:
        messages.error(request, "ساخت برنامه فقط با مربی یا مدیر است.")
        return redirect("plans")
    boxer = get_object_or_404(BoxerProfile, pk=boxer_id) if boxer_id else _boxer(request.user)
    if not boxer:
        messages.error(request, "ورزشکار انتخاب نشده است.")
        return redirect("coach_console")
    TrainingPlan.objects.filter(boxer=boxer, status=DRAFT).delete()
    NutritionPlan.objects.filter(boxer=boxer, status=DRAFT).delete()
    generate_plans(boxer)
    messages.success(request, "پیش‌نویس هوش مصنوعی ساخته شد؛ پس از کامنت و تأیید شما به ورزشکار نشان داده می‌شود.")
    return redirect("coach_boxer", boxer_id=boxer.id)


@login_required
def save_note(request, kind, obj_id):
    if request.method != "POST" or not request.user.is_coach:
        return redirect("plans")
    model = TrainingPlan if kind == "training" else NutritionPlan
    obj = get_object_or_404(model, pk=obj_id)
    obj.coach_note = request.POST.get("coach_note", "").strip()
    obj.coach = request.user
    obj.save(update_fields=["coach_note", "coach"])
    messages.success(request, "یادداشت مربی ذخیره شد.")
    return redirect("coach_boxer", boxer_id=obj.boxer_id)


@login_required
def approve(request, plan_id):
    return _approve(request, TrainingPlan, plan_id, "برنامهٔ تمرین")


@login_required
def approve_nutrition(request, plan_id):
    return _approve(request, NutritionPlan, plan_id, "برنامهٔ غذایی")


def _approve(request, model, plan_id, label):
    if request.method != "POST":
        return redirect("plans")
    if not request.user.is_coach:
        messages.error(request, "تأیید برنامه فقط با مربی یا مدیر است.")
        return redirect("plans")
    obj = get_object_or_404(model, pk=plan_id)
    obj.status = APPROVED
    obj.coach = request.user
    obj.approved_at = timezone.now()
    obj.save()
    messages.success(request, f"{label} تأیید شد و حالا در پروفایل ورزشکار دیده می‌شود.")
    return redirect("coach_boxer", boxer_id=obj.boxer_id)


@login_required
def reopen(request, kind, obj_id):
    """Send an approved plan back to draft so the athlete no longer sees it."""
    if request.method != "POST" or not request.user.is_coach:
        return redirect("plans")
    model = TrainingPlan if kind == "training" else NutritionPlan
    obj = get_object_or_404(model, pk=obj_id)
    obj.status = DRAFT
    obj.approved_at = None
    obj.save(update_fields=["status", "approved_at"])
    messages.success(request, "برنامه به حالت پیش‌نویس بازگشت و از دید ورزشکار پنهان شد.")
    return redirect("coach_boxer", boxer_id=obj.boxer_id)
