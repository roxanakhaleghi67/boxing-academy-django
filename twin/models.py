from django.db import models


class ChannelLink(models.Model):
    """Link an athlete's profile to their Telegram/WhatsApp so the assistant talks there too."""

    class Channel(models.TextChoices):
        TELEGRAM = "telegram", "تلگرام"
        WHATSAPP = "whatsapp", "واتساپ"

    boxer = models.ForeignKey("accounts.BoxerProfile", related_name="channel_links", on_delete=models.CASCADE)
    channel = models.CharField("کانال", max_length=10, choices=Channel.choices)
    handle = models.CharField("شماره یا شناسه", max_length=60, blank=True)
    external_id = models.CharField("شناسهٔ چت", max_length=80, blank=True)
    code = models.CharField("کد اتصال", max_length=10, unique=True)
    is_verified = models.BooleanField("تأییدشده", default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ("boxer", "channel")
        ordering = ["channel"]

    def __str__(self):
        return f"{self.boxer} — {self.get_channel_display()}"


class Device(models.Model):
    """A phone or smartwatch the athlete connects to stream live status."""

    class Kind(models.TextChoices):
        PHONE = "phone", "گوشی"
        WATCH = "watch", "ساعت هوشمند"
        BAND = "band", "مچ‌بند"
        SCALE = "scale", "ترازوی هوشمند"

    boxer = models.ForeignKey("accounts.BoxerProfile", related_name="devices", on_delete=models.CASCADE)
    kind = models.CharField("نوع", max_length=10, choices=Kind.choices)
    name = models.CharField("نام دستگاه", max_length=60)
    provider = models.CharField("سازنده", max_length=40, blank=True)
    is_connected = models.BooleanField("وصل", default=False)
    battery_pct = models.PositiveSmallIntegerField("باتری", null=True, blank=True)
    last_sync = models.DateTimeField("آخرین همگام‌سازی", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_connected", "kind"]

    def __str__(self):
        return f"{self.name} ({self.get_kind_display()})"


class ExternalProfile(models.Model):
    """Athlete's profile on outside systems (championship, federation, ranking)."""

    class Platform(models.TextChoices):
        CHAMPIONSHIP = "championship", "سامانهٔ قهرمانی"
        FEDERATION = "federation", "فدراسیون بوکس"
        RANKING = "ranking", "رنکینگ بین‌المللی"
        OTHER = "other", "سایر"

    boxer = models.ForeignKey("accounts.BoxerProfile", related_name="external_profiles", on_delete=models.CASCADE)
    platform = models.CharField("سامانه", max_length=14, choices=Platform.choices)
    title = models.CharField("عنوان", max_length=80, blank=True)
    url = models.URLField("لینک پروفایل")
    is_verified = models.BooleanField("تأییدشده", default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["platform"]

    def __str__(self):
        return f"{self.boxer} — {self.get_platform_display()}"


class TwinSnapshot(models.Model):
    """One measured/estimated state of the athlete's digital twin."""

    boxer = models.ForeignKey("accounts.BoxerProfile", related_name="twin_snapshots", on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    readiness = models.PositiveSmallIntegerField("آمادگی", default=60)
    fatigue = models.PositiveSmallIntegerField("خستگی", default=40)
    load = models.PositiveSmallIntegerField("بار تمرینی", default=55)
    recovery = models.PositiveSmallIntegerField("ریکاوری", default=60)
    power = models.PositiveSmallIntegerField("قدرت", default=60)
    speed = models.PositiveSmallIntegerField("سرعت", default=60)
    endurance = models.PositiveSmallIntegerField("استقامت", default=60)
    technique = models.PositiveSmallIntegerField("تکنیک", default=60)
    weight_kg = models.DecimalField("وزن", max_digits=5, decimal_places=1, null=True, blank=True)
    resting_hr = models.PositiveSmallIntegerField("ضربان استراحت", null=True, blank=True)
    sleep_h = models.DecimalField("خواب (ساعت)", max_digits=4, decimal_places=1, null=True, blank=True)
    hrv = models.PositiveSmallIntegerField("HRV", null=True, blank=True)
    # Real sensor fields (phone / watch / Bluetooth chest strap).
    heart_rate = models.PositiveSmallIntegerField("ضربان لحظه‌ای", null=True, blank=True)
    max_hr = models.PositiveSmallIntegerField("حداکثر ضربان", null=True, blank=True)
    steps = models.PositiveIntegerField("قدم", null=True, blank=True)
    active_kcal = models.PositiveIntegerField("کالری فعال", null=True, blank=True)
    workout_min = models.PositiveSmallIntegerField("دقیقهٔ تمرین", null=True, blank=True)
    source = models.CharField("منبع", max_length=40, default="simulated")
    note = models.CharField("یادداشت", max_length=160, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.boxer} @ {self.created_at:%Y-%m-%d}"

    @property
    def level(self):
        if self.readiness < 50 or self.fatigue >= 80:
            return "critical"
        if self.readiness < 68 or self.fatigue >= 65:
            return "warning"
        return "ok"

    @property
    def level_fa(self):
        return {"critical": "بحرانی", "warning": "هشدار", "ok": "پایدار"}[self.level]

    @property
    def factors(self):
        return {
            "قدرت": self.power,
            "سرعت": self.speed,
            "استقامت": self.endurance,
            "تکنیک": self.technique,
            "ریکاوری": self.recovery,
        }


class WhatIfScenario(models.Model):
    """A what-if experiment run on the digital twin."""

    boxer = models.ForeignKey("accounts.BoxerProfile", related_name="scenarios", on_delete=models.CASCADE)
    name = models.CharField("سناریو", max_length=120)
    params = models.JSONField("ورودی‌ها", default=dict)
    result = models.JSONField("نتیجه", default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.name


class Alert(models.Model):
    class Level(models.TextChoices):
        INFO = "info", "اطلاع"
        WARNING = "warning", "هشدار"
        CRITICAL = "critical", "بحرانی"

    boxer = models.ForeignKey("accounts.BoxerProfile", related_name="alerts", on_delete=models.CASCADE)
    level = models.CharField("سطح", max_length=10, choices=Level.choices, default=Level.INFO)
    title = models.CharField(max_length=140)
    body = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    is_read = models.BooleanField("خوانده‌شده", default=False)
    sent_site = models.BooleanField("در سایت", default=True)
    sent_telegram = models.BooleanField("تلگرام", default=False)
    sent_whatsapp = models.BooleanField("واتساپ", default=False)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.get_level_display()} — {self.title}"
