from django.db import models


class TrainingPlan(models.Model):
    class Status(models.TextChoices):
        AI = "ai", "پیش‌نویس هوش مصنوعی"
        APPROVED = "approved", "تأییدشدهٔ مربی"

    boxer = models.ForeignKey("accounts.BoxerProfile", related_name="training_plans", on_delete=models.CASCADE)
    coach = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL)
    title = models.CharField("عنوان", max_length=120)
    week_start = models.DateField("شروع هفته")
    status = models.CharField("وضعیت", max_length=10, choices=Status.choices, default=Status.AI)
    summary = models.TextField("خلاصه", blank=True)
    generated_by = models.CharField("تولیدکننده", max_length=40, default="AI (نمایشی)")
    coach_note = models.TextField("یادداشت مربی", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    approved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-week_start"]

    def __str__(self):
        return f"{self.boxer} — {self.title}"

    @property
    def is_visible(self):
        return self.status == self.Status.APPROVED


class TrainingDay(models.Model):
    plan = models.ForeignKey(TrainingPlan, related_name="days", on_delete=models.CASCADE)
    day = models.CharField("روز", max_length=12)
    focus = models.CharField("هدف", max_length=90)
    detail = models.TextField("شرح", blank=True)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order"]


class NutritionPlan(models.Model):
    boxer = models.ForeignKey("accounts.BoxerProfile", related_name="nutrition_plans", on_delete=models.CASCADE)
    coach = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL)
    title = models.CharField("عنوان", max_length=120, default="برنامهٔ غذایی هفتگی")
    status = models.CharField("وضعیت", max_length=10, choices=TrainingPlan.Status.choices, default=TrainingPlan.Status.AI)
    summary = models.TextField("خلاصه", blank=True)
    kcal = models.PositiveIntegerField("کالری روزانه", null=True, blank=True)
    protein_g = models.PositiveIntegerField("پروتئین (گرم)", null=True, blank=True)
    carbs_g = models.PositiveIntegerField("کربوهیدرات (گرم)", null=True, blank=True)
    fat_g = models.PositiveIntegerField("چربی (گرم)", null=True, blank=True)
    coach_note = models.TextField("یادداشت مربی", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    approved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.boxer} — {self.title}"

    @property
    def is_visible(self):
        return self.status == TrainingPlan.Status.APPROVED


class NutritionMeal(models.Model):
    plan = models.ForeignKey(NutritionPlan, related_name="meals", on_delete=models.CASCADE)
    name = models.CharField("وعده", max_length=40)
    items = models.TextField("محتوا", blank=True)
    kcal = models.PositiveIntegerField(null=True, blank=True)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order"]
