from django.contrib import admin

from .models import Alert, ChannelLink, Device, ExternalProfile, TwinSnapshot, WhatIfScenario


@admin.register(TwinSnapshot)
class TwinSnapshotAdmin(admin.ModelAdmin):
    list_display = ("boxer", "readiness", "fatigue", "recovery", "load", "created_at", "source")
    list_filter = ("source", "created_at")
    search_fields = ("boxer__user__username", "boxer__user__display_name")
    date_hierarchy = "created_at"
    autocomplete_fields = ("boxer",)


@admin.register(Alert)
class AlertAdmin(admin.ModelAdmin):
    list_display = ("boxer", "level", "title", "sent_telegram", "sent_whatsapp", "is_read", "created_at")
    list_filter = ("level", "is_read", "sent_telegram", "sent_whatsapp")
    search_fields = ("boxer__user__username", "title", "body")
    date_hierarchy = "created_at"
    autocomplete_fields = ("boxer",)


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ("boxer", "kind", "name", "provider", "is_connected", "battery_pct", "last_sync")
    list_filter = ("kind", "is_connected")
    search_fields = ("boxer__user__username", "name", "provider")
    autocomplete_fields = ("boxer",)


@admin.register(ChannelLink)
class ChannelLinkAdmin(admin.ModelAdmin):
    list_display = ("boxer", "channel", "handle", "code", "is_verified", "created_at")
    list_filter = ("channel", "is_verified")
    search_fields = ("boxer__user__username", "handle", "code", "external_id")
    autocomplete_fields = ("boxer",)


@admin.register(ExternalProfile)
class ExternalProfileAdmin(admin.ModelAdmin):
    list_display = ("boxer", "platform", "title", "url", "is_verified")
    list_filter = ("platform", "is_verified")
    search_fields = ("boxer__user__username", "title", "url")
    autocomplete_fields = ("boxer",)


@admin.register(WhatIfScenario)
class WhatIfScenarioAdmin(admin.ModelAdmin):
    list_display = ("boxer", "name", "created_at")
    search_fields = ("boxer__user__username", "name")
    date_hierarchy = "created_at"
    autocomplete_fields = ("boxer",)
