from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import Role, User, BoxerProfile


class RegisterForm(UserCreationForm):
    first_name = forms.CharField(label="نام", max_length=40)
    last_name = forms.CharField(label="نام خانوادگی", max_length=40)
    phone = forms.CharField(label="شمارهٔ موبایل", max_length=20)
    roles = forms.ModelMultipleChoiceField(
        label="نقش (می‌توانید چند نقش انتخاب کنید)",
        queryset=Role.objects.all(),
        widget=forms.CheckboxSelectMultiple,
        required=True,
    )
    weight_kg = forms.DecimalField(label="وزن (کیلوگرم)", max_digits=5, decimal_places=1, required=False)
    height_cm = forms.IntegerField(label="قد (سانتی‌متر)", required=False)
    branch = forms.ChoiceField(label="شاخه", choices=BoxerProfile.Branch.choices, initial="general", required=False)

    class Meta:
        model = User
        fields = ("username", "first_name", "last_name", "phone", "roles", "password1", "password2")

    def clean_username(self):
        # Usernames are unique across the club (case-insensitive).
        name = self.cleaned_data["username"]
        if User.objects.filter(username__iexact=name).exists():
            raise forms.ValidationError("این نام کاربری قبلاً گرفته شده است.")
        return name

    def clean_phone(self):
        phone = (self.cleaned_data.get("phone") or "").strip()
        digits = "".join(ch for ch in phone if ch.isdigit())
        if len(digits) < 10:
            raise forms.ValidationError("شمارهٔ موبایل معتبر نیست.")
        return phone


class PhoneVerifyForm(forms.Form):
    code = forms.CharField(label="کد تأیید پیامک‌شده", max_length=6)
