from django.db import models


class Term(models.Model):
    class Kind(models.TextChoices):
        GENERAL = "general", "عمومی"
        SPECIAL = "special", "تخصصی"

    code = models.CharField("کد", max_length=8, unique=True)
    title = models.CharField("عنوان", max_length=80)
    kind = models.CharField("نوع", max_length=10, choices=Kind.choices)
    order = models.PositiveSmallIntegerField("ترتیب", default=0)
    description = models.TextField("توضیح", blank=True)

    class Meta:
        ordering = ["order"]

    def __str__(self):
        return f"{self.code} — {self.title}"


class Test(models.Model):
    class Direction(models.TextChoices):
        HIGHER = "higher", "بیشتر بهتر"
        LOWER = "lower", "کمتر بهتر"

    term = models.ForeignKey(Term, related_name="tests", on_delete=models.CASCADE)
    name = models.CharField("نام تست", max_length=80)
    unit = models.CharField("واحد", max_length=20, blank=True)
    direction = models.CharField("جهت", max_length=6, choices=Direction.choices, default=Direction.HIGHER)
    max_score = models.PositiveSmallIntegerField("حداکثر نمره", default=20)
    intl_standard = models.DecimalField("شاخص بین‌المللی", max_digits=8, decimal_places=2, null=True, blank=True)
    olympic_record = models.DecimalField("رکورد المپیک", max_digits=8, decimal_places=2, null=True, blank=True)
    is_sample_data = models.BooleanField("دادهٔ نمونه", default=True)
    note = models.CharField(max_length=200, blank=True)

    def __str__(self):
        return f"{self.name} ({self.term.code})"


class TestScore(models.Model):
    boxer = models.ForeignKey("accounts.BoxerProfile", related_name="scores", on_delete=models.CASCADE)
    test = models.ForeignKey(Test, related_name="scores", on_delete=models.CASCADE)
    date = models.DateField()
    value = models.DecimalField("مقدار", max_digits=8, decimal_places=2)

    class Meta:
        ordering = ["-date"]
        unique_together = ("boxer", "test", "date")

    def __str__(self):
        return f"{self.boxer} · {self.test.name} = {self.value}"

    def _norm(self, ref):
        if ref in (None, 0):
            return 0.0
        try:
            v, r = float(self.value), float(ref)
        except (TypeError, ValueError):
            return 0.0
        if self.test.direction == Test.Direction.LOWER:
            return max(0.0, min(1.0, r / v)) if v else 0.0
        return max(0.0, min(1.0, v / r))

    @property
    def score(self):
        # 0..max_score based on how close the value is to the Olympic reference
        ref = self.test.olympic_record or self.test.intl_standard
        return round(self._norm(ref) * self.test.max_score, 1)

    @property
    def percent_of_olympic(self):
        return round(self._norm(self.test.olympic_record) * 100, 1)

    @property
    def percent_of_intl(self):
        return round(self._norm(self.test.intl_standard) * 100, 1)

    @property
    def gap_to_olympic(self):
        if self.test.olympic_record is None:
            return None
        try:
            return round(float(self.test.olympic_record) - float(self.value), 2)
        except (TypeError, ValueError):
            return None

    @property
    def state(self):
        p = self.percent_of_intl
        if p >= 100:
            return "قهرمانی"
        if p >= 85:
            return "نزدیک به بین‌المللی"
        if p >= 60:
            return "در حال پیشرفت"
        return "نیازمند توجه"

    @property
    def eta_months(self):
        """Illustrative time-to-goal estimate (about 5 percentage points a month)."""
        p = self.percent_of_olympic
        if p >= 100:
            return 0
        return max(1, round((100 - p) / 5))


class Benchmark(models.Model):
    """Public readiness factors and Olympic references (sample data, replace with verified sources)."""
    class Metric(models.TextChoices):
        PUNCH_OUTPUT = "punch", "توان و سرعت ضربه"
        AEROBIC = "aerobic", "استقامت هوازی"
        STRENGTH = "strength", "قدرت"
        SPEED = "speed", "سرعت"
        AGILITY = "agility", "چابکی"
        REACTION = "reaction", "زمان واکنش"
        BODY = "body", "ترکیب بدنی"

    metric = models.CharField("شاخص", max_length=12, choices=Metric.choices)
    title = models.CharField(max_length=80)
    unit = models.CharField(max_length=20, blank=True)
    amateur_standard = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    elite_standard = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    olympic_reference = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    direction = models.CharField(max_length=6, choices=Test.Direction.choices, default=Test.Direction.HIGHER)
    is_sample_data = models.BooleanField(default=True)

    def __str__(self):
        return self.title
