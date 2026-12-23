from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        BOXER = "boxer", "ورزشکار"
        COACH = "coach", "مربی"
        MANAGER = "manager", "مدیر"

    role = models.CharField("نقش", max_length=12, choices=Role.choices, default=Role.BOXER)
    display_name = models.CharField("نام نمایشی", max_length=80, blank=True)
    phone = models.CharField("موبایل", max_length=20, blank=True)

    def __str__(self):
        return self.display_name or self.get_full_name() or self.username

    @property
    def is_coach(self):
        return self.role in (self.Role.COACH, self.Role.MANAGER)


class BoxerProfile(models.Model):
    class Branch(models.TextChoices):
        GENERAL = "general", "همگانی (بدون مسابقه)"
        CHAMPION = "champion", "قهرمانی (مسابقه)"

    class Stance(models.TextChoices):
        ORTHODOX = "orthodox", "اورتودکس (راست‌دست)"
        SOUTHPAW = "southpaw", "ساوت‌پاو (چپ‌دست)"

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="boxer")
    height_cm = models.PositiveIntegerField("قد (سانتی‌متر)", null=True, blank=True)
    weight_kg = models.DecimalField("وزن (کیلوگرم)", max_digits=5, decimal_places=1, null=True, blank=True)
    birth_date = models.DateField("تاریخ تولد", null=True, blank=True)
    stance = models.CharField("دست برتر", max_length=10, choices=Stance.choices, default=Stance.ORTHODOX)
    branch = models.CharField("شاخه", max_length=10, choices=Branch.choices, default=Branch.GENERAL)
    weight_class = models.CharField("وزن‌کلاس", max_length=40, blank=True)
    current_term = models.ForeignKey("academy.Term", null=True, blank=True, on_delete=models.SET_NULL, related_name="boxers")
    coach = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="trainees")
    city = models.CharField(max_length=60, blank=True)
    bio = models.TextField(blank=True)
    joined_at = models.DateField(auto_now_add=True)

    def __str__(self):
        return f"{self.user}"

    @property
    def latest_scores(self):
        out = {}
        for s in self.scores.select_related("test").order_by("test_id", "-date"):
            out.setdefault(s.test_id, s)
        return list(out.values())

    @property
    def terms_progress(self):
        from academy.models import Term
        rows = []
        for term in Term.objects.all():
            tests = list(term.tests.all())
            done = [s for s in self.latest_scores if s.test.term_id == term.id]
            rows.append({"term": term, "done": len(done), "total": len(tests)})
        return rows
