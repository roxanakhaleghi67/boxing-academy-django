from django.contrib import admin
from .models import Alert, ChannelLink, Device, ExternalProfile, TwinSnapshot, WhatIfScenario


@admin.register(TwinSnapshot)
class TwinSnapshotAdmin(admin.ModelAdmin):
    list_display = ("boxer", "readiness", "fatigue", "recovery", "created_at")
    list_filter = ("source",)


@admin.register(Alert)
class AlertAdmin(admin.ModelAdmin):
    list_display = ("boxer", "level", "title", "sent_telegram", "sent_whatsapp", "created_at")
    list_filter = ("level",)


admin.site.register([ChannelLink, Device, ExternalProfile, WhatIfScenario])
