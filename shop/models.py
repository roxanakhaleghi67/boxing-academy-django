from django.db import models
from django.utils.text import slugify


class Category(models.Model):
    name = models.CharField("نام", max_length=60)
    slug = models.SlugField(unique=True, blank=True)

    class Meta:
        verbose_name_plural = "categories"

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name, allow_unicode=True)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Product(models.Model):
    category = models.ForeignKey(Category, related_name="products", on_delete=models.SET_NULL, null=True, blank=True)
    name = models.CharField("نام", max_length=120)
    slug = models.SlugField(unique=True, blank=True)
    price = models.PositiveIntegerField("قیمت (تومان)")
    old_price = models.PositiveIntegerField("قیمت پیش از تخفیف", null=True, blank=True)
    image_url = models.CharField("تصویر", max_length=300, blank=True)
    rating = models.DecimalField("امتیاز", max_digits=2, decimal_places=1, default=4.5)
    stock = models.PositiveIntegerField("موجودی", default=10)
    short = models.CharField("توضیح کوتاه", max_length=160, blank=True)
    description = models.TextField("توضیح", blank=True)
    is_featured = models.BooleanField("ویژه", default=False)

    class Meta:
        ordering = ["-is_featured", "name"]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name, allow_unicode=True)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name

    @property
    def discount_percent(self):
        if self.old_price and self.old_price > self.price:
            return round((self.old_price - self.price) / self.old_price * 100)
        return 0


class Order(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "در انتظار پرداخت"
        PAID = "paid", "پرداخت‌شده"
        SENT = "sent", "ارسال‌شده"

    user = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL)
    full_name = models.CharField("نام", max_length=120)
    phone = models.CharField("موبایل", max_length=20)
    note = models.TextField("یادداشت", blank=True)
    total = models.PositiveIntegerField("مبلغ کل", default=0)
    status = models.CharField("وضعیت", max_length=10, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"سفارش #{self.pk} — {self.full_name}"


class OrderItem(models.Model):
    order = models.ForeignKey(Order, related_name="items", on_delete=models.CASCADE)
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True)
    name = models.CharField(max_length=120)
    qty = models.PositiveSmallIntegerField(default=1)
    price = models.PositiveIntegerField(default=0)

    def __str__(self):
        return f"{self.name} × {self.qty}"
