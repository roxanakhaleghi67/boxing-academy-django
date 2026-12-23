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

    class Meta:
        ordering = ["-published_at"]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.title, allow_unicode=True)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.title


class NewsItem(models.Model):
    title = models.CharField("عنوان", max_length=200)
    body = models.TextField("متن", blank=True)
    source_name = models.CharField("منبع", max_length=80, blank=True)
    source_url = models.URLField("لینک منبع", blank=True)
    published_at = models.DateTimeField("زمان")
    is_pinned = models.BooleanField("سنجاق", default=False)

    class Meta:
        ordering = ["-is_pinned", "-published_at"]

    def __str__(self):
        return self.title


class Document(models.Model):
    class Kind(models.TextChoices):
        JUDGING = "judging", "قوانین داوری"
        RULES = "rules", "مقررات باشگاه"
        FORM = "form", "فرم و مدرک"
        GUIDE = "guide", "راهنما"

    title = models.CharField("عنوان", max_length=160)
    kind = models.CharField("دسته", max_length=12, choices=Kind.choices, default=Kind.JUDGING)
    description = models.CharField("توضیح", max_length=300, blank=True)
    url = models.URLField("لینک فایل", blank=True)
    body = models.TextField("متن", blank=True)

    class Meta:
        ordering = ["kind", "title"]

    def __str__(self):
        return self.title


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
