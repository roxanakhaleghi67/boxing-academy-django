from django.contrib import admin
from .models import ClassSession, Enrollment


@admin.register(ClassSession)
class ClassSessionAdmin(admin.ModelAdmin):
    list_display = ("name", "weekday", "start_time", "end_time", "coach", "level", "capacity")
    list_filter = ("weekday", "branch")


@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ("session", "boxer", "created_at")
