from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import User, BoxerProfile


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ("username", "display_name", "role", "is_staff")
    fieldsets = UserAdmin.fieldsets + (("نقش و مشخصات", {"fields": ("role", "display_name", "phone")}),)


@admin.register(BoxerProfile)
class BoxerProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "branch", "current_term", "weight_class", "coach")
    list_filter = ("branch", "current_term")
    search_fields = ("user__username", "user__display_name", "user__first_name", "user__last_name")
