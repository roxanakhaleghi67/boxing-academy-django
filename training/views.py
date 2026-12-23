from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils import timezone

from .models import TrainingPlan, NutritionPlan
from .services import generate_plans


@login_required
def plans(request):
    boxer = getattr(request.user, "boxer", None)
    ctx = {
        "boxer": boxer,
        "training": TrainingPlan.objects.filter(boxer=boxer).first() if boxer else None,
        "nutrition": NutritionPlan.objects.filter(boxer=boxer).first() if boxer else None,
        "all_training": TrainingPlan.objects.filter(boxer=boxer)[:10] if boxer else [],
    }
    return render(request, "pages/plans.html", ctx)


@login_required
def generate(request):
    if request.method != "POST":
        return redirect("plans")
    boxer = getattr(request.user, "boxer", None)
    if not boxer:
        messages.error(request, "برای ساخت برنامه ابتدا باید پروفایل ورزشکار داشته باشید.")
        return redirect("plans")
    TrainingPlan.objects.filter(boxer=boxer, status=TrainingPlan.Status.AI).delete()
    NutritionPlan.objects.filter(boxer=boxer, status=TrainingPlan.Status.AI).delete()
    generate_plans(boxer)
    messages.success(request, "پیش‌نویس هوش مصنوعی ساخته شد و برای تأیید مربی آماده است.")
    return redirect("plans")


@login_required
def approve(request, plan_id):
    if request.method != "POST":
        return redirect("plans")
    plan = TrainingPlan.objects.filter(pk=plan_id).first()
    if not plan:
        return redirect("plans")
    if not request.user.is_coach:
        messages.error(request, "تأیید برنامه فقط با مربی یا مدیر است.")
        return redirect("plans")
    plan.status = TrainingPlan.Status.APPROVED
    plan.coach = request.user
    plan.approved_at = timezone.now()
    plan.save()
    messages.success(request, "برنامه تأیید شد و برای ورزشکار نمایش داده می‌شود.")
    return redirect("plans")
