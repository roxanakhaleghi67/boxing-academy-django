import random

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render

from . import sms
from .forms import PhoneVerifyForm, RegisterForm
from django.conf import settings

from .models import BoxerProfile, PhoneVerification, Role, User


def _code():
    return f"{random.randint(0, 999999):06d}"


def _send_code(user):
    code = _code()
    PhoneVerification.objects.create(phone=user.phone, code=code)
    sms.send(user.phone, f"کد تأیید باشگاه بوکس خالقی: {code}")
    return code


def register(request):
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.display_name = f"{user.first_name} {user.last_name}".strip()
            user.phone = form.cleaned_data["phone"]
            user.access_approved = False
            user.save()
            user.roles.set(form.cleaned_data["roles"])
            if user.is_athlete:
                BoxerProfile.objects.create(
                    user=user,
                    branch=form.cleaned_data.get("branch") or "general",
                    weight_kg=form.cleaned_data.get("weight_kg"),
                    height_cm=form.cleaned_data.get("height_cm"),
                )
            _send_code(user)
            request.session["verify_user"] = user.pk
            messages.success(request, "ثبت‌نام انجام شد. کد پیامک‌شده را وارد کنید.")
            return redirect("verify_phone")
    else:
        form = RegisterForm()
    return render(request, "pages/register.html", {"form": form})


def verify_phone(request):
    uid = request.session.get("verify_user")
    if not uid:
        return redirect("register")
    user = get_object_or_404(User, pk=uid)
    if request.method == "POST":
        if request.POST.get("resend"):
            _send_code(user)
            messages.success(request, "کد تازه پیامک شد.")
            return redirect("verify_phone")
        form = PhoneVerifyForm(request.POST)
        if form.is_valid():
            v = PhoneVerification.objects.filter(phone=user.phone, verified=False).first()
            if not v or v.is_expired:
                messages.error(request, "کد منقضی شده است؛ دوباره درخواست کنید.")
            elif v.code != form.cleaned_data["code"].strip():
                v.tries += 1
                v.save(update_fields=["tries"])
                messages.error(request, "کد نادرست است.")
            else:
                v.verified = True
                v.save(update_fields=["verified"])
                user.phone_verified = True
                user.save(update_fields=["phone_verified"])
                request.session.pop("verify_user", None)
                login(request, user)
                messages.success(request, "موبایل تأیید شد. حساب در انتظار تأیید ادمین است.")
                return redirect("pending")
    else:
        form = PhoneVerifyForm()
    return render(request, "pages/verify_phone.html", {"form": form, "phone": user.phone})


@login_required
def pending(request):
    return render(request, "pages/pending.html")


@login_required
def approvals(request):
    """Admin grants the chosen roles their access."""
    if not request.user.is_admin_role:
        return redirect("dashboard")
    if request.method == "POST":
        u = get_object_or_404(User, pk=request.POST.get("user_id"))
        names = request.POST.getlist("roles")
        if names:
            u.sync_roles(names)
        u.access_approved = True
        u.save(update_fields=["access_approved"])
        messages.success(request, f"دسترسی {u} تأیید شد.")
        return redirect("approvals")
    users = User.objects.filter(access_approved=False).prefetch_related("roles")
    return render(request, "pages/approvals.html", {"users": users,
                                                    "roles": Role.objects.order_by("name")})


@login_required
def team(request):
    """Head coach grants a coach permission to see the athletes' data."""
    if not request.user.is_head_coach:
        return redirect("dashboard")
    if request.method == "POST":
        u = get_object_or_404(User, pk=request.POST.get("user_id"))
        u.view_granted = request.POST.get("grant") == "1"
        u.save(update_fields=["view_granted"])
        messages.success(request, "اجازهٔ مشاهده به‌روزرسانی شد.")
        return redirect("team")
    coaches = User.objects.filter(roles__name__in=["coach", "assistant_coach"]).distinct().prefetch_related("roles")
    return render(request, "pages/team.html", {"coaches": coaches})


# ---------------------------------------------------------------------------
# اعلان‌ها (منشن سر مربی و کامنت‌های تازه)
# ---------------------------------------------------------------------------
from .models import Notification


@login_required
def notifications(request):
    items = request.user.notifications.all()[:60]
    Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
    return render(request, "pages/notifications.html", {"items": items})


# ---------------------------------------------------------------------------
# بازیابی رمز: کد پیامکی (به‌جای ایمیل) + لینک امن برای ادمین
# ---------------------------------------------------------------------------
def reset_start(request):
    """ورود نام کاربری یا موبایل، ارسال کد، و رفتن به مرحلهٔ کد."""
    if request.method == "POST":
        who = (request.POST.get("who") or "").strip()
        user = (User.objects.filter(username__iexact=who).first()
                or User.objects.filter(phone=who).first())
        if not user or not user.phone:
            messages.error(request, "کاربری با این نام کاربری یا موبایل پیدا نشد، "
                                    "یا شمارهٔ موبایل برای این حساب ثبت نشده است.")
            return redirect("reset_start")
        code = _send_code(user)
        request.session["reset_user"] = user.pk
        sms.send(user.phone, f"کد بازیابی رمز باشگاه: {code}")
        messages.success(request, "کد بازیابی پیامک شد.")
        return redirect("reset_verify")
    return render(request, "pages/reset_start.html")


def reset_verify(request):
    uid = request.session.get("reset_user")
    if not uid:
        return redirect("reset_start")
    user = get_object_or_404(User, pk=uid)
    if request.method == "POST":
        code = (request.POST.get("code") or "").strip()
        p1 = request.POST.get("password1") or ""
        p2 = request.POST.get("password2") or ""
        v = PhoneVerification.objects.filter(phone=user.phone, verified=False).first()
        if not v or v.is_expired or v.code != code:
            messages.error(request, "کد نادرست یا منقضی است.")
        elif len(p1) < 8:
            messages.error(request, "رمز تازه باید حداقل ۸ نویسه باشد.")
        elif p1 != p2:
            messages.error(request, "دو رمز یکسان نیستند.")
        else:
            v.verified = True
            v.save(update_fields=["verified"])
            user.set_password(p1)
            user.save(update_fields=["password"])
            request.session.pop("reset_user", None)
            messages.success(request, "رمز تازه ثبت شد. حالا وارد شو.")
            return redirect("login")
    return render(request, "pages/reset_verify.html", {"phone": user.phone})


@login_required
def password_link(request, user_id):
    """لینک امن تغییر رمز برای یک کاربر؛ فقط ادمین آن را می‌بیند و دستی می‌دهد."""
    if not request.user.is_admin_role:
        return redirect("dashboard")
    from django.contrib.auth.tokens import default_token_generator
    from django.urls import reverse
    from django.utils.encoding import force_bytes
    from django.utils.http import urlsafe_base64_encode

    target = get_object_or_404(User, pk=user_id)
    link = request.build_absolute_uri(reverse("password_reset_confirm", kwargs={
        "uidb64": urlsafe_base64_encode(force_bytes(target.pk)),
        "token": default_token_generator.make_token(target),
    }))
    return render(request, "pages/password_link.html", {"target": target, "link": link,
                                                        "people": User.objects.all()[:40]})


# ---------------------------------------------------------------------------
# کنسول افراد: نقش‌ها، تأیید موبایل، ورود ادمین به هر حساب
# ---------------------------------------------------------------------------
def _admin_only(request):
    return request.user.is_authenticated and (request.user.is_admin_role
                                              or request.user.is_superuser)


@login_required
def people(request):
    """فهرست همهٔ حساب‌ها؛ ادمین نقش‌ها را هر وقت بخواهد تغییر می‌دهد."""
    if not _admin_only(request):
        return redirect("dashboard")
    if request.method == "POST":
        target = get_object_or_404(User, pk=request.POST.get("user_id"))
        action = request.POST.get("action") or "roles"
        if action == "verify_phone":
            target.phone_verified = True
            target.access_approved = True
            target.save(update_fields=["phone_verified", "access_approved"])
            messages.success(request, f"موبایل {target} دستی تأیید شد.")
        else:
            names = request.POST.getlist("roles")
            if target == request.user and "admin" not in names:
                messages.error(request, "نقش ادمین خودت را نمی‌توانی برداری.")
            else:
                target.sync_roles(names)
                messages.success(request, f"نقش‌های {target} ذخیره شد.")
                if not target.access_approved:
                    target.access_approved = True
                    target.save(update_fields=["access_approved"])
        return redirect("people")
    return render(request, "pages/people.html", {
        "users": User.objects.prefetch_related("roles").order_by("username"),
        "roles": Role.objects.order_by("name"),
        "unapproved": User.objects.filter(access_approved=False).count(),
    })


@login_required
def impersonate(request, user_id):
    """ادمین برای رفع مشکل داخل حساب کاربر می‌رود و با یک دکمه برمی‌گردد."""
    if not _admin_only(request) or request.method != "POST":
        return redirect("dashboard")
    target = get_object_or_404(User, pk=user_id)
    if target.pk == request.user.pk:
        return redirect("people")
    original_id = request.user.pk
    from django.contrib.auth import login as auth_login

    auth_login(request, target)
    # نکته: login کاربرِ متفاوت، سشن را پاک می‌کند؛ پس نشانهٔ بازگشت بعد از ورود ثبت می‌شود.
    request.session["impersonator"] = original_id
    request.session.save()
    messages.success(request, f"به حساب {target} وارد شدی. با دکمهٔ «بازگشت به حساب ادمین» بیرون بیا.")
    return redirect("dashboard")


@login_required
def stop_impersonate(request):
    original_id = request.session.get("impersonator")
    if original_id and request.method == "POST":
        from django.contrib.auth import login as auth_login

        original = User.objects.filter(pk=original_id, is_active=True).first()
        if original:
            auth_login(request, original)
            request.session.pop("impersonator", None)
            messages.success(request, "به حساب ادمین برگشتی.")
    return redirect("dashboard")


@login_required
def sms_codes(request):
    """کدهای تأییدی که هنوز مصرف نشده‌اند، تا وقتی سرویس پیامک وصل نیست."""
    if not _admin_only(request):
        return redirect("dashboard")
    if request.method == "POST":
        target = get_object_or_404(User, pk=request.POST.get("user_id"))
        target.phone_verified = True
        target.save(update_fields=["phone_verified"])
        messages.success(request, f"موبایل {target} تأیید شد.")
        return redirect("sms_codes")
    items = []
    for v in PhoneVerification.objects.filter(verified=False).order_by("-created_at")[:30]:
        user = User.objects.filter(phone=v.phone).first()
        items.append({"code": v.code, "phone": v.phone, "user": user,
                      "expired": v.is_expired, "created_at": v.created_at})
    return render(request, "pages/sms_codes.html",
                  {"items": items, "provider": getattr(settings, "SMS_PROVIDER", "console")})
