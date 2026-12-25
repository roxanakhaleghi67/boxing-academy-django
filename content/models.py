from django.db import models
from django.utils.text import slugify


class Article(models.Model):
    class Kind(models.TextChoices):
        SCIENTIFIC = "scientific", "علمی"
        ANALYSIS = "analysis", "تحلیلی"
        NUTRITION = "nutrition", "تغذیه و ریکاوری"

    title = models.CharField("عنوان", max_length=160)
    slug = models.SlugField(unique=True, blank=True)
    kind = models.CharField("دسته", max_length=12, choices=Kind.choices, default=Kind.SCIENTIFIC)
    summary = models.CharField("خلاصه", max_length=300, blank=True)
    body = models.TextField("متن")
    cover_url = models.CharField("تصویر", max_length=300, blank=True)
    author = models.CharField("نویسنده", max_length=80, blank=True)
    read_minutes = models.PositiveSmallIntegerField("زمان مطالعه (دقیقه)", default=5)
    published_at = models.DateField("تاریخ انتشار")
    is_featured = models.BooleanField("ویژه", default=False)
    source_name = models.CharField("منبع", max_length=120, blank=True)
    source_url = models.URLField("لینک منبع", blank=True)
    is_auto = models.BooleanField("خودکار", default=False)
    title_fa = models.CharField("عنوان فارسی", max_length=200, blank=True)
    summary_fa = models.CharField("خلاصهٔ فارسی", max_length=400, blank=True)
    summary_source = models.CharField("روش خلاصه", max_length=12, blank=True,
                                      choices=[("mt", "مترجم خودکار"),
                                               ("extractive", "استخراجی"),
                                               ("manual", "دستی")])
    translated_at = models.DateTimeField("زمان ترجمه", null=True, blank=True)
    full_fa = models.TextField("ترجمهٔ کامل فارسی", blank=True)
    analysis_fa = models.TextField("تحلیل و نتیجه‌گیری", blank=True)
    full_status = models.CharField("وضعیت ترجمهٔ کامل", max_length=10, blank=True)
    analysis_status = models.CharField("وضعیت تحلیل", max_length=10, blank=True)
    ai_at = models.DateTimeField("آخرین کار هوش مصنوعی", null=True, blank=True)

    class Meta:
        ordering = ["-published_at"]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.title, allow_unicode=True)
        super().save(*args, **kwargs)

    @property
    def display_title(self):
        return self.title_fa or self.title

    @property
    def display_summary(self):
        return self.summary_fa or self.summary

    def __str__(self):
        return self.title


class NewsItem(models.Model):
    title = models.CharField("عنوان", max_length=200)
    body = models.TextField("متن", blank=True)
    source_name = models.CharField("منبع", max_length=80, blank=True)
    source_url = models.URLField("لینک منبع", blank=True)
    published_at = models.DateTimeField("زمان")
    is_pinned = models.BooleanField("سنجاق", default=False)
    is_auto = models.BooleanField("خودکار", default=False)
    title_fa = models.CharField("عنوان فارسی", max_length=200, blank=True)
    summary_fa = models.CharField("خلاصهٔ فارسی", max_length=400, blank=True)
    image_url = models.URLField("تصویر", max_length=500, blank=True)
    image_credit = models.CharField("اعتبار تصویر", max_length=200, blank=True)
    summary_source = models.CharField("روش ترجمه", max_length=12, blank=True)
    translated_at = models.DateTimeField("زمان ترجمه", null=True, blank=True)
    full_fa = models.TextField("ترجمهٔ کامل فارسی", blank=True)
    analysis_fa = models.TextField("تحلیل و نتیجه‌گیری", blank=True)
    full_status = models.CharField("وضعیت ترجمهٔ کامل", max_length=10, blank=True)
    analysis_status = models.CharField("وضعیت تحلیل", max_length=10, blank=True)
    ai_at = models.DateTimeField("آخرین کار هوش مصنوعی", null=True, blank=True)

    class Meta:
        ordering = ["-is_pinned", "-published_at"]
        constraints = [
            models.UniqueConstraint(fields=["source_url"], name="uniq_news_source_url",
                                    condition=~models.Q(source_url=""))
        ]

    @property
    def display_title(self):
        return self.title_fa or self.title

    @property
    def display_summary(self):
        return self.summary_fa or self.body

    @property
    def is_translated(self):
        return bool(self.title_fa)

    def __str__(self):
        return self.title


class Document(models.Model):
    class Kind(models.TextChoices):
        JUDGING = "judging", "قوانین داوری"
        RULES = "rules", "مقررات باشگاه"
        FORM = "form", "فرم و مدرک"
        GUIDE = "guide", "راهنما"

    class Scope(models.TextChoices):
        GENERAL = "general", "عمومی"
        COACH = "coach", "روش سرمربی"

    title = models.CharField("عنوان", max_length=160)
    kind = models.CharField("دسته", max_length=12, choices=Kind.choices, default=Kind.JUDGING)
    description = models.CharField("توضیح", max_length=300, blank=True)
    url = models.URLField("لینک فایل", blank=True)
    body = models.TextField("متن", blank=True)
    scope = models.CharField("دامنه", max_length=10, choices=Scope.choices, default=Scope.GENERAL)
    author = models.CharField("نویسنده/منبع", max_length=80, blank=True)
    full_fa = models.TextField("ترجمهٔ کامل فارسی", blank=True)
    analysis_fa = models.TextField("تحلیل و نتیجه‌گیری", blank=True)
    full_status = models.CharField("وضعیت ترجمهٔ کامل", max_length=10, blank=True)
    analysis_status = models.CharField("وضعیت تحلیل", max_length=10, blank=True)
    ai_at = models.DateTimeField("آخرین کار هوش مصنوعی", null=True, blank=True)

    class Meta:
        ordering = ["kind", "title"]

    @property
    def display_summary(self):
        return self.description or (self.body or "")[:280]

    def __str__(self):
        return self.title


class Technique(models.Model):
    """کتابخانهٔ حرکت: ضربه، دفاع، کار پا، ترکیب و تاکتیک، با فیلم مرجع."""

    class Category(models.TextChoices):
        PUNCH = "punch", "ضربه"
        DEFENSE = "defense", "دفاع"
        FOOTWORK = "footwork", "کار پا"
        COMBO = "combo", "ترکیب"
        TACTIC = "tactic", "تاکتیک"
        CONDITION = "condition", "آمادگی جسمانی"

    class Level(models.TextChoices):
        BASIC = "basic", "پایه"
        INTER = "inter", "متوسط"
        ELITE = "elite", "پیشرفته"

    class Stance(models.TextChoices):
        ANY = "any", "هر دو دست"
        ORTHODOX = "orthodox", "ارتودوکس (چپ جلو)"
        SOUTHPAW = "southpaw", "ساوث‌پاو (راست جلو)"

    title = models.CharField("نام حرکت", max_length=120)
    slug = models.SlugField(unique=True, blank=True)
    category = models.CharField("دسته", max_length=12, choices=Category.choices, default=Category.PUNCH)
    level = models.CharField("سطح", max_length=8, choices=Level.choices, default=Level.BASIC)
    stance = models.CharField("دست‌برتر", max_length=10, choices=Stance.choices, default=Stance.ANY)
    order = models.PositiveSmallIntegerField("ترتیب", default=0)
    summary = models.CharField("چکیده", max_length=280, blank=True)
    description = models.TextField("توضیح کامل", blank=True)
    key_points = models.TextField("نکات کلیدی", blank=True, help_text="هر نکته در یک خط")
    common_mistakes = models.TextField("خطاهای رایج", blank=True, help_text="هر خطا در یک خط")
    coach_note = models.CharField("نکتهٔ سرمربی", max_length=280, blank=True)
    video_url = models.URLField("فیلم آموزشی (لینک)", blank=True)
    video = models.FileField("فیلم آموزشی (فایل)", upload_to="techniques/video", blank=True)
    ref_video = models.FileField("فیلم مرجع مقایسه", upload_to="techniques/ref", blank=True)
    is_published = models.BooleanField("منتشرشده", default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["category", "order", "title"]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.title, allow_unicode=True)
        super().save(*args, **kwargs)

    @property
    def video_src(self):
        if self.video:
            return self.video.url
        return self.video_url

    @property
    def ref_src(self):
        if self.ref_video:
            return self.ref_video.url
        return ""

    @property
    def point_list(self):
        return [x.strip() for x in (self.key_points or "").splitlines() if x.strip()]

    @property
    def mistake_list(self):
        return [x.strip() for x in (self.common_mistakes or "").splitlines() if x.strip()]

    def __str__(self):
        return self.title


class AppRelease(models.Model):
    """نسخهٔ منتشرشدهٔ اپ اندروید؛ مبنای دکمهٔ به‌روزرسانی و اعلان نسخهٔ تازه."""

    version_code = models.PositiveIntegerField("کد نسخه", unique=True)
    version_name = models.CharField("نام نسخه", max_length=20)
    notes = models.TextField("تغییرات این نسخه", blank=True)
    apk = models.FileField("فایل APK", upload_to="app/", blank=True)
    apk_url = models.CharField("آدرس فایل", max_length=200, blank=True,
                               help_text="اگر خالی باشد، media/app/boxing-academy.apk استفاده می‌شود.")
    published_at = models.DateTimeField("انتشار", auto_now_add=True)
    is_current = models.BooleanField("نسخهٔ فعلی", default=True)
    notified = models.BooleanField("اعلان فرستاده شد", default=False)

    class Meta:
        ordering = ["-version_code"]

    def __str__(self):
        return f"{self.version_name} ({self.version_code})"

    @property
    def url(self):
        if self.apk:
            return self.apk.url
        return self.apk_url or "/media/app/boxing-academy.apk"

    @property
    def note_list(self):
        return [x.strip(" -•") for x in (self.notes or "").splitlines() if x.strip()]

    @classmethod
    def current(cls):
        return cls.objects.filter(is_current=True).first() or cls.objects.first()


class Feedback(models.Model):
    class Kind(models.TextChoices):
        SUGGESTION = "suggestion", "پیشنهاد"
        CRITICISM = "criticism", "انتقاد"
        REPORT = "report", "گزارش مشکل"

    name = models.CharField("نام", max_length=80, blank=True)
    email = models.EmailField("ایمیل", blank=True)
    kind = models.CharField("نوع", max_length=12, choices=Kind.choices, default=Kind.SUGGESTION)
    message = models.TextField("متن")
    created_at = models.DateTimeField(auto_now_add=True)
    is_reviewed = models.BooleanField("بررسی‌شده", default=False)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.get_kind_display()} — {self.name or 'ناشناس'}"
