from django.contrib import admin

from .models import ClassSession, Enrollment


class EnrollmentInline(admin.TabularInline):
    model = Enrollment
    extra = 0
    readonly_fields = ("created_at",)


@admin.register(ClassSession)
class ClassSessionAdmin(admin.ModelAdmin):
    list_display = ("name", "get_weekday_display", "start_time", "end_time", "coach", "level", "branch", "capacity")
    list_filter = ("weekday", "branch", "level")
    list_editable = ("capacity",)
    search_fields = ("name", "level")
    autocomplete_fields = ("coach",)
    inlines = [EnrollmentInline]


@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ("session", "boxer", "created_at")
    list_filter = ("session",)
    search_fields = ("boxer__user__username", "boxer__user__display_name")
    autocomplete_fields = ("boxer", "session")
