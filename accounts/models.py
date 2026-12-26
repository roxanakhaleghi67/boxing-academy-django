from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


class Notification(models.Model):
    """اعلان درون‌سایتی: منشن، کامنت تازه، تأیید یا رد برنامه."""

    user = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="notifications")
    text = models.CharField("متن", max_length=300)
    url = models.CharField("لینک", max_length=300, blank=True)
    is_read = models.BooleanField("خوانده‌شده", default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    @classmethod
    def push(cls, user, text, url=""):
        if user is None:
            return None
        return cls.objects.create(user=user, text=text[:300], url=url[:300])

    def __str__(self):
        return f"{self.user} — {self.text[:40]}"


class Role(models.Model):
    """One of the club's roles. A user can hold several at once."""

    class Name(models.TextChoices):
        ATHLETE = "athlete", "ورزشکار"
        COACH = "coach", "مربی"
        HEAD_COACH = "head_coach", "سر مربی"
        ASSISTANT_COACH = "assistant_coach", "کمک مربی"
        MANAGER = "manager", "مدیر"
        ADMIN = "admin", "ادمین"

    name = models.CharField("نقش", max_length=20, choices=Name.choices, unique=True)

    def __str__(self):
        return self.get_name_display()


# نقش‌هایی که صاحبشان باید نقش ورزشکار را هم داشته باشد تا دوقلوی دیجیتال خودش را بسازد
STAFF_ROLES = {"coach", "assistant_coach", "head_coach", "manager", "admin"}


class User(AbstractUser):
    # A person may be, for example, both a coach and an athlete.
    roles = models.ManyToManyField(Role, related_name="users", blank=True, verbose_name="نقش‌ها")
    display_name = models.CharField("نام نمایشی", max_length=80, blank=True)
    phone = models.CharField("موبایل", max_length=20, blank=True)
    phone_verified = models.BooleanField("موبایل تأییدشده", default=False)
    # The role access itself is granted only after an admin approves it.
    access_approved = models.BooleanField("دسترسی تأییدشده", default=False)
    # A coach sees every profile only after the head coach grants it.
    view_granted = models.BooleanField("اجازهٔ مشاهدهٔ همهٔ پروفایل‌ها", default=False)
    last_seen = models.DateTimeField("آخرین فعالیت", null=True, blank=True)

    def __str__(self):
        return self.display_name or self.get_full_name() or self.username

    # ---- role helpers -------------------------------------------------
    @property
    def role_names(self):
        return set(self.roles.values_list("name", flat=True))

    @property
    def is_athlete(self):
        return "athlete" in self.role_names

    @property
    def is_coach(self):
        return bool(self.role_names & {"coach", "assistant_coach", "head_coach"})

    @property
    def is_head_coach(self):
        return "head_coach" in self.role_names

    @property
    def is_assistant(self):
        return "assistant_coach" in self.role_names

    @property
    def is_manager(self):
        """مدیر باشگاه: مالی، قراردادها، رویدادها و تحلیل."""
        return "manager" in self.role_names

    @property
    def can_comment(self):
        """چه کسی می‌تواند برای ورزشکار کامنت بگذارد."""
        return bool(self.role_names & {"coach", "assistant_coach", "head_coach",
                                       "manager", "admin"}) or self.is_superuser

    @property
    def is_admin_role(self):
        return "admin" in self.role_names or self.is_superuser

    @property
    def role_labels(self):
        return [r.get_name_display() for r in self.roles.all()]

    @property
    def can_view_all_profiles(self):
        """Head coach sees everyone; a coach/assistant only once granted."""
        return (self.is_head_coach or self.is_admin_role or self.is_manager
                or (self.is_coach and self.view_granted))

    @property
    def can_approve_plans(self):
        """Only the head coach approves training and nutrition plans."""
        return self.is_head_coach

    def ensure_athlete_access(self):
        """هر مربی، سر مربی، مدیر و ادمین نقش ورزشکار و پروفایل ورزشکاری هم دارد."""
        role, _ = Role.objects.get_or_create(name=Role.Name.ATHLETE)
        if not self.roles.filter(name=Role.Name.ATHLETE).exists():
            self.roles.add(role)
        profile, created = BoxerProfile.objects.get_or_create(user=self)
        if created:
            profile.branch = BoxerProfile.Branch.GENERAL
            profile.save(update_fields=["branch"])
        return profile

    def sync_roles(self, names):
        """نقش‌ها را تنظیم می‌کند و اگر نقش کادری باشد، نقش ورزشکار را هم می‌دهد."""
        names = {n for n in names if n}
        if names & STAFF_ROLES:
            names.add(Role.Name.ATHLETE)
        for name, _label in Role.Name.choices:
            Role.objects.get_or_create(name=name)
        self.roles.set(Role.objects.filter(name__in=names))
        if names & STAFF_ROLES:
            self.ensure_athlete_access()
        return self.roles.all()

    def touch(self):
        User.objects.filter(pk=self.pk).update(last_seen=timezone.now())


class PhoneVerification(models.Model):
    """A one-time code sent by SMS to confirm a phone number at sign-up."""

    phone = models.CharField(max_length=20)
    code = models.CharField(max_length=6)
    created_at = models.DateTimeField(auto_now_add=True)
    verified = models.BooleanField(default=False)
    tries = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.phone} {'✓' if self.verified else '…'}"

    @property
    def is_expired(self):
        return (timezone.now() - self.created_at).total_seconds() > 300


class BoxerProfile(models.Model):
    class Branch(models.TextChoices):
        GENERAL = "general", "همگانی (بدون مسابقه)"
        CHAMPION = "champion", "قهرمانی (مسابقه)"

    class Stance(models.TextChoices):
        ORTHODOX = "orthodox", "اورتودکس (راست‌دست)"
        SOUTHPAW = "southpaw", "ساوت‌پاو (چپ‌دست)"

    class Sex(models.TextChoices):
        MALE = "male", "مرد"
        FEMALE = "female", "زن"

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="boxer")
    height_cm = models.PositiveIntegerField("قد (سانتی‌متر)", null=True, blank=True)
    weight_kg = models.DecimalField("وزن (کیلوگرم)", max_digits=5, decimal_places=1, null=True, blank=True)
    birth_date = models.DateField("تاریخ تولد", null=True, blank=True)
    sex = models.CharField("جنسیت", max_length=8, choices=Sex.choices, default=Sex.MALE)
    # اندازه‌های دور بدن (سانتی‌متر) برای محاسبهٔ ترکیب بدن و شکل واقعی‌تر
    neck_cm = models.PositiveSmallIntegerField("دور گردن", null=True, blank=True)
    chest_cm = models.PositiveSmallIntegerField("دور سینه", null=True, blank=True)
    waist_cm = models.PositiveSmallIntegerField("دور کمر", null=True, blank=True)
    hip_cm = models.PositiveSmallIntegerField("دور باسن", null=True, blank=True)
    bicep_cm = models.PositiveSmallIntegerField("دور بازو", null=True, blank=True)
    thigh_cm = models.PositiveSmallIntegerField("دور ران", null=True, blank=True)
    stance = models.CharField("دست برتر", max_length=10, choices=Stance.choices, default=Stance.ORTHODOX)
    branch = models.CharField("شاخه", max_length=10, choices=Branch.choices, default=Branch.GENERAL)
    weight_class = models.CharField("وزن‌کلاس", max_length=40, blank=True)
    current_term = models.ForeignKey("academy.Term", null=True, blank=True, on_delete=models.SET_NULL, related_name="boxers")
    coach = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="trainees")
    city = models.CharField(max_length=60, blank=True)
    bio = models.TextField(blank=True)
    # Photos of the athlete, used by the digital twin so the model looks like its owner.
    face_photo = models.ImageField("عکس چهره", upload_to="boxers/face/", blank=True)
    body_photo = models.ImageField("عکس تمام‌قد", upload_to="boxers/body/", blank=True)
    # Per-athlete secret token for real device data (watch / Health Connect / Bluetooth).
    ingest_token = models.CharField("توکن دریافت داده", max_length=64, unique=True, null=True, blank=True)
    # تحلیل نمودار روند که هوش مصنوعی محلی برای ورزشکار می‌نویسد
    trend_analysis = models.TextField("تحلیل روند", blank=True)
    # نقاطی که خود ورزشکار یا مربی درد گزارش کرده (کلیدهای ناحیه، جداشده با کاما).
    # تنها منبع واقعیِ نقاط آسیب روی لایهٔ استخوان همین است؛ چیزی از خودمان ساخته نمی‌شود.
    pain_points = models.CharField("نقاط درد ثبت‌شده", max_length=200, blank=True)
    trend_status = models.CharField("وضعیت تحلیل روند", max_length=10, blank=True)
    trend_at = models.DateTimeField("زمان تحلیل روند", null=True, blank=True)
    joined_at = models.DateField(auto_now_add=True)

    def ensure_ingest_token(self):
        if not self.ingest_token:
            import secrets
            self.ingest_token = secrets.token_urlsafe(24)
            self.save(update_fields=["ingest_token"])
        return self.ingest_token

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
