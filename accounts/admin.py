from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import BoxerProfile, PhoneVerification, Role, User

admin.site.site_header = "پنل مدیریت آکادمی بوکس خالقی"
admin.site.site_title = "مدیریت خالقی"
admin.site.index_title = "همهٔ بخش‌ها را از این‌جا مدیریت کنید"


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ("name",)


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ("username", "display_name", "phone", "access_approved", "is_staff", "is_active")
    list_filter = ("access_approved", "phone_verified", "view_granted", "is_staff", "is_superuser", "is_active")
    filter_horizontal = ("roles", "groups", "user_permissions")
    search_fields = ("username", "display_name", "first_name", "last_name", "phone", "email")
    fieldsets = UserAdmin.fieldsets + (
        ("نقش و مشخصات", {"fields": ("roles", "display_name", "phone", "phone_verified", "access_approved", "view_granted")}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("نقش و مشخصات", {"fields": ("roles", "display_name", "phone")}),
    )


@admin.register(PhoneVerification)
class PhoneVerificationAdmin(admin.ModelAdmin):
    list_display = ("phone", "code", "verified", "tries", "created_at")
    list_filter = ("verified",)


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
