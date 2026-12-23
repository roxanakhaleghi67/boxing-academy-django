from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import User, BoxerProfile


class RegisterForm(UserCreationForm):
    display_name = forms.CharField(label="نام و نام خانوادگی", max_length=80)
    phone = forms.CharField(label="موبایل", max_length=20, required=False)
    weight_kg = forms.DecimalField(label="وزن (کیلوگرم)", max_digits=5, decimal_places=1, required=False)
    height_cm = forms.IntegerField(label="قد (سانتی‌متر)", required=False)
    branch = forms.ChoiceField(label="شاخه", choices=BoxerProfile.Branch.choices, initial="general")

    class Meta:
        model = User
        fields = ("username", "display_name", "phone", "weight_kg", "height_cm", "branch", "password1", "password2")
