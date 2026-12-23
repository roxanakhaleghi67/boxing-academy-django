from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render

from .models import ClassSession, Enrollment


def timetable(request):
    return render(request, "pages/timetable.html", {"sessions": ClassSession.objects.select_related("coach")})


@login_required
def enroll(request, session_id):
    if request.method != "POST":
        return redirect("timetable")
    session = get_object_or_404(ClassSession, pk=session_id)
    boxer = getattr(request.user, "boxer", None)
    if not boxer:
        messages.error(request, "برای ثبت‌نام ابتدا پروفایل ورزشکار بسازید.")
        return redirect("register")
    if session.is_full:
        messages.error(request, "ظرفیت این کلاس تکمیل است.")
        return redirect("timetable")
    Enrollment.objects.get_or_create(session=session, boxer=boxer)
    messages.success(request, f"در «{session.name}» ثبت‌نام شدید.")
    return redirect("timetable")
