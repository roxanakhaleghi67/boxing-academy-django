from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import BoxerProfile, User

admin.site.site_header = "پنل مدیریت آکادمی بوکس خالقی"
admin.site.site_title = "مدیریت خالقی"
admin.site.index_title = "همهٔ بخش‌ها را از این‌جا مدیریت کنید"


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ("username", "display_name", "role", "is_staff", "is_active")
    list_filter = ("role", "is_staff", "is_superuser", "is_active")
    search_fields = ("username", "display_name", "first_name", "last_name", "phone", "email")
    fieldsets = UserAdmin.fieldsets + (
        ("نقش و مشخصات", {"fields": ("role", "display_name", "phone")}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("نقش و مشخصات", {"fields": ("role", "display_name", "phone")}),
    )


@admin.register(BoxerProfile)
class BoxerProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "branch", "current_term", "weight_class", "weight_kg", "coach")
    list_filter = ("branch", "current_term", "stance", "city")
    search_fields = ("user__username", "user__display_name", "user__first_name", "user__last_name", "weight_class")
    autocomplete_fields = ("user", "coach")
    fieldsets = (
        ("کاربر", {"fields": ("user", "branch", "coach", "current_term")}),
        ("بدن و سبک", {"fields": ("height_cm", "weight_kg", "birth_date", "stance", "weight_class")}),
        ("سایر", {"fields": ("city", "bio")}),
    )
