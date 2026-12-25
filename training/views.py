"""Coach-centric plan flow.

An AI draft is generated (coach only), the coach writes a comment and can
regenerate, and only an approved plan becomes visible to the athlete.
"""
import re
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_POST

from accounts.models import BoxerProfile, Notification, User
from academy.models import Comment
from academy import ocr
from academy.models import Test, TestScore, TestSheet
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
    if not request.user.can_view_all_profiles:
        messages.error(request, "مشاهدهٔ اطلاعات ورزشکاران فقط با اجازهٔ سر مربی ممکن است.")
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
    if not request.user.can_view_all_profiles:
        messages.error(request, "مشاهدهٔ اطلاعات ورزشکاران فقط با اجازهٔ سر مربی ممکن است.")
        return redirect("plans")
    boxer = get_object_or_404(BoxerProfile, pk=boxer_id)

    if request.method == "POST" and (request.POST.get("comment") or "").strip():
        if not request.user.can_comment:
            messages.error(request, "گذاشتن کامنت فقط برای مربی، سر مربی، مدیر و ادمین است.")
        else:
            text = request.POST["comment"].strip()[:2000]
            comment = Comment.objects.create(author=request.user, boxer=boxer, text=text)
            people = {u.pk: u for u in User.objects.all()}
            chosen = [people[int(pk)] for pk in request.POST.getlist("mentions")
                      if pk.isdigit() and int(pk) in people]
            # منشن با @نام هم شناسایی می‌شود
            for u in people.values():
                if u == request.user:
                    continue
                names = [u.first_name, u.last_name, f"{u.first_name} {u.last_name}".strip()]
                if any(n and f"@{n}" in text for n in names):
                    chosen.append(u)
            seen, targets = set(), []
            for u in chosen:
                if u.pk not in seen:
                    seen.add(u.pk)
                    targets.append(u)
            if targets:
                comment.mentions.set(targets)
            where = f"/training/boxer/{boxer.pk}/"
            for u in targets:
                Notification.push(u, f"{request.user.display_name or request.user.username} "
                                     f"تو را در کامنت پروفایل {boxer.user} منشن کرد.", where)
            if boxer.user_id not in seen:
                Notification.push(boxer.user, f"کامنت تازه از "
                                              f"{request.user.display_name or request.user.username} "
                                              f"روی پروفایل تو.", "/dashboard/")
            messages.success(request, "کامنت ثبت شد." + (" سر مربی منشن شد." if targets else ""))
        return redirect("coach_boxer", boxer_id=boxer.pk)

    ctx = {
        "boxer": boxer,
        "training_drafts": boxer.training_plans.filter(status=DRAFT),
        "training_approved": boxer.training_plans.filter(status=APPROVED)[:6],
        "nutrition_drafts": boxer.nutrition_plans.filter(status=DRAFT),
        "nutrition_approved": boxer.nutrition_plans.filter(status=APPROVED)[:6],
        "comments": boxer.comments.select_related("author").prefetch_related("mentions")[:30],
        "mentionable": User.objects.filter(
            roles__name__in=["head_coach", "coach", "assistant_coach", "manager", "admin"]
        ).exclude(pk=request.user.pk).distinct()[:20],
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
    if not request.user.can_approve_plans:
        messages.error(request, "تأیید نهایی برنامهٔ تمرین و غذا فقط با سر مربی است؛ ادمین هم نمی‌تواند جای او تأیید کند.")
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
    if request.method != "POST" or not request.user.can_approve_plans:
        messages.error(request, "رد یا بازگرداندن برنامه فقط با سر مربی است.")
        return redirect("plans")
    model = TrainingPlan if kind == "training" else NutritionPlan
    obj = get_object_or_404(model, pk=obj_id)
    obj.status = DRAFT
    obj.approved_at = None
    obj.save(update_fields=["status", "approved_at"])
    messages.success(request, "برنامه به حالت پیش‌نویس بازگشت و از دید ورزشکار پنهان شد.")
    return redirect("coach_boxer", boxer_id=obj.boxer_id)


# --- test sheets: photo -> OCR -> confirm -> scores ---------------------------

def _can_manage_scores(user):
    return user.is_authenticated and user.can_view_all_profiles


@login_required
def test_sheet(request, boxer_id):
    """Upload a photographed test sheet, read it with OCR and review the rows."""
    if not _can_manage_scores(request.user):
        messages.error(request, "ثبت نمرهٔ آزمون‌ها فقط با مربی یا سر مربی است.")
        return redirect("plans")
    boxer = get_object_or_404(BoxerProfile, pk=boxer_id)
    tests = list(Test.objects.select_related("term").order_by("term__order", "id"))
    ctx = {
        "boxer": boxer, "tests": tests, "rows": None, "raw": "",
        "ocr_ok": ocr.available(),
        "date": timezone.localdate().isoformat(),
        "sheet": None,
    }
    if request.method == "POST":
        upload = request.FILES.get("sheet")
        date_raw = (request.POST.get("date") or "").strip()
        if date_raw:
            ctx["date"] = date_raw
        if not upload:
            messages.error(request, "عکسی انتخاب نشد.")
        elif not ocr.available():
            messages.error(request, "موتور OCR روی سرور نصب نیست.")
        else:
            sheet = TestSheet.objects.create(boxer=boxer, uploaded_by=request.user, image=upload)
            raw = ""
            try:
                raw = ocr.image_to_text(sheet.image.path)
            except Exception:
                raw = ""
            sheet.ocr_text = raw
            sheet.save(update_fields=["ocr_text"])
            rows = ocr.parse_rows(raw, tests)
            ctx.update({"rows": rows, "raw": raw, "sheet": sheet})
            if not rows:
                messages.info(request, "متنی با عدد پیدا نشد؛ می‌توانی نمره‌ها را دستی وارد کنی.")
    return render(request, "pages/test_sheet.html", ctx)


@login_required
@require_POST
def test_sheet_save(request, boxer_id):
    """Save the confirmed rows of a test sheet as TestScore records."""
    if not _can_manage_scores(request.user):
        messages.error(request, "ثبت نمرهٔ آزمون‌ها فقط با مربی یا سر مربی است.")
        return redirect("plans")
    boxer = get_object_or_404(BoxerProfile, pk=boxer_id)
    day = parse_date((request.POST.get("date") or "").strip()) or timezone.localdate()
    saved = 0
    seen = set()
    for key in list(request.POST.keys()):
        m = re.match(r"row_(\d+)_test$", key)
        if not m:
            continue
        i = m.group(1)
        if not request.POST.get(f"row_{i}_on"):
            continue
        test_id = request.POST.get(key)
        raw = (request.POST.get(f"row_{i}_value") or "").strip().translate(
            str.maketrans("۰۱۲۳۴۵۶۷۸۹٫", "0123456789.")
        ).replace(",", ".")
        if not test_id or not raw:
            continue
        try:
            value = Decimal(raw)
        except (InvalidOperation, ValueError):
            continue
        test = Test.objects.filter(pk=test_id).first()
        if not test or test.id in seen:
            continue
        seen.add(test.id)
        TestScore.objects.update_or_create(
            boxer=boxer, test=test, date=day, defaults={"value": value}
        )
        saved += 1
    if saved:
        messages.success(request, f"{saved} نمره ثبت شد و در پروفایل {boxer} دیده می‌شود.")
    else:
        messages.error(request, "نمره‌ای برای ثبت انتخاب نشد.")
    return redirect("coach_boxer", boxer_id=boxer.id)
