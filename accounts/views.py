from django.contrib import messages
from django.contrib.auth import login
from django.shortcuts import redirect, render

from .forms import RegisterForm
from .models import BoxerProfile


def register(request):
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            BoxerProfile.objects.create(user=user, branch=form.cleaned_data.get("branch", "general"))
            login(request, user)
            messages.success(request, "خوش آمدید! پروفایل ورزشکار شما ساخته شد.")
            return redirect("dashboard")
    else:
        form = RegisterForm()
    return render(request, "pages/register.html", {"form": form})
