from django.db import models


class ClassSession(models.Model):
    class Weekday(models.IntegerChoices):
        SAT = 0, "شنبه"
        SUN = 1, "یک‌شنبه"
        MON = 2, "دوشنبه"
        TUE = 3, "سه‌شنبه"
        WED = 4, "چهارشنبه"
        THU = 5, "پنج‌شنبه"
        FRI = 6, "جمعه"

    name = models.CharField("عنوان کلاس", max_length=80)
    coach = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL)
    weekday = models.IntegerField("روز هفته", choices=Weekday.choices, default=Weekday.SAT)
    start_time = models.TimeField("شروع")
    end_time = models.TimeField("پایان")
    level = models.CharField("سطح", max_length=40, blank=True)
    branch = models.CharField("شاخه", max_length=10, choices=[("general", "همگانی"), ("champion", "قهرمانی"), ("all", "همه")], default="all")
    capacity = models.PositiveSmallIntegerField("ظرفیت", default=20)
    description = models.TextField("توضیح", blank=True)

    class Meta:
        ordering = ["weekday", "start_time"]

    def __str__(self):
        return f"{self.name} — {self.get_weekday_display()} {self.start_time:%H:%M}"

    @property
    def taken(self):
        return self.enrollments.count()

    @property
    def is_full(self):
        return self.taken >= self.capacity


class Enrollment(models.Model):
    session = models.ForeignKey(ClassSession, related_name="enrollments", on_delete=models.CASCADE)
    boxer = models.ForeignKey("accounts.BoxerProfile", related_name="enrollments", on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("session", "boxer")

    def __str__(self):
        return f"{self.boxer} → {self.session}"
