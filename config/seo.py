"""Automatic SEO for the public pages (deterministic, no AI calls).

Provides:
- clean Persian meta descriptions built from page content;
- default meta / OpenGraph / Twitter tags through a context processor;
- robots.txt and sitemap.xml;
- JSON-LD structured data (SportsClub, Article, Product).
"""
import json
import re
from html import unescape

from django.conf import settings
from django.http import HttpResponse
from django.urls import reverse

SITE_NAME = "باشگاه بوکس خالقی"
SITE_DESC = (
    "آکادمی و باشگاه تخصصی بوکس: ترم‌بندی، تست و ارزیابی، برنامهٔ تمرین و تغذیه "
    "با هوش مصنوعی، مقایسه با رکوردهای المپیک، کلاس‌ها، فروشگاه و محتوای تخصصی."
)

_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")

# title, description for public pages (keyed by URL name)
PAGES = {
    "home": ("باشگاه بوکس خالقی — پرورش بوکسور بر پایهٔ طرح درس",
             "آکادمی تخصصی بوکس خالقی: طرح درس ترم‌بندی‌شده، تست و ارزیابی، برنامهٔ تمرین و تغذیه، مقایسه با رکوردهای المپیک، دوقلوی دیجیتال ورزشکار، کلاس‌ها و فروشگاه."),
    "academy": ("طرح درس و ترم‌های آموزشی — باشگاه بوکس خالقی",
                "ترم‌های آموزشی باشگاه بوکس خالقی با طرح درس مدون، مهارت‌ها و تست‌های پایان هر ترم."),
    "timetable": ("کلاس‌ها و ثبت‌نام — باشگاه بوکس خالقی",
                  "زمان‌بندی کلاس‌های بوکس، ظرفیت هر کلاس و ثبت‌نام آنلاین در باشگاه خالقی."),
    "compare": ("مقایسه با استانداردهای بین‌المللی و المپیک — خالقی",
                "مقایسهٔ آمادگی و رکوردهای ورزشکار با استانداردهای بین‌المللی و المپیک و مسیر پیشرفت."),
    "plans": ("برنامهٔ تمرین و تغذیه — خالقی",
              "برنامهٔ تمرین و تغذیهٔ اختصاصی که مربی ارشد تأیید می‌کند؛ پیشرفت ورزشکار در دوقلوی دیجیتال پایش می‌شود."),
    "shop": ("فروشگاه لوازم بوکس — خالقی",
             "فروشگاه اینترنتی لوازم بوکس: دستکش، باند و محافظ، کیسه و لباس تمرین با قیمت و موجودی مشخص."),
    "product": ("فروشگاه لوازم بوکس — خالقی", "جزئیات کالا در فروشگاه لوازم بوکس خالقی."),
    "articles": ("مقالات علمی و تحلیلی بوکس — خالقی",
                 "مقالات علمی، تحلیلی و تغذیه‌ای دربارهٔ بوکس، تمرین، ریکاوری و وزن‌کشی، همراه با منبع."),
    "articles_scientific": ("مقالات علمی بوکس — خالقی",
                            "مقالات علمی دربارهٔ تمرین، فیزیولوژی و آسیب‌های بوکس با منبع معتبر."),
    "articles_analysis": ("مقالات تحلیلی بوکس — خالقی",
                          "تحلیل فنی و تاکتیکی بوکس: سبک‌ها، ترکیب ضربه‌ها و راهبرد مبارزه."),
    "article": ("مقاله — خالقی", "مقالات علمی و تحلیلی بوکس در آکادمی خالقی."),
    "news": ("اخبار بوکس — خالقی",
             "تازه‌ترین اخبار بوکس ایران و جهان از منابع معتبر، به‌روزرسانی خودکار روزانه."),
    "techniques": ("کتابخانهٔ حرکت بوکس — خالقی",
                   "فیلم آموزشی کوتاه هر ضربه، دفاع، کار پا و تاکتیک بوکس با نکات کلیدی و مقایسهٔ حرکت ورزشکار با فیلم مرجع."),
    "coach_method": ("دانش و روش سرمربی — خالقی",
                     "متن‌های فنی سرمربی باشگاه که هوش مصنوعی سایت پاسخ‌هایش را بر پایهٔ آن‌ها می‌دهد."),
    "sources": ("منبع‌شناسی رکوردها — خالقی",
                "منبع علمی هر رکورد و شاخص بوکس: نام مقاله، تعداد مطالعه و تاریخ همگام‌سازی."),
    "system_intro": ("معرفی سیستم برای فدراسیون‌ها و دانشگاه‌ها — خالقی",
                     "سامانهٔ یکپارچهٔ آموزش، پایش و پرورش قهرمان بوکس برای فدراسیون‌ها، کمیته‌های ملی و پژوهش دانشگاهی."),
    "app_page": ("اپ اندروید باشگاه — خالقی",
                 "دانلود و نصب اپ اندروید باشگاه بوکس خالقی با اتصال بلوتوث سنسور ضربان قلب."),
    "guide": ("راهنمای ورزشکار — خالقی",
              "راهنمای گام‌به‌گام عضویت، تست‌ها، دوقلوی دیجیتال، اتصال ساعت و نصب سایت روی گوشی."),
    "documents": ("مستندات و قوانین داوری — خالقی",
                  "قوانین داوری بوکس و مقررات باشگاه خالقی در یک‌جا."),
    "feedback": ("انتقاد و پیشنهاد — خالقی",
                 "انتقاد و پیشنهاد خود را برای بهترشدن باشگاه و آکادمی بوکس خالقی بفرستید."),
}

# Pages that must stay out of search results.
NOINDEX_NAMES = {
    "dashboard", "lab", "team_chat", "coach_console", "coach_lab", "coach_boxer",
    "approvals", "team", "cart", "checkout", "login", "register", "verify_phone",
    "pending", "offline", "ask", "ask_stream", "ingest", "simulate_view",
    "body_measure", "photo_upload", "refresh", "device_list", "channel_list",
    "external_list", "alerts_read", "telegram_webhook",
}
NOINDEX_PREFIXES = (
    "/admin/", "/accounts/", "/twin/", "/chat/", "/training/", "/dashboard/",
    "/shop/cart/", "/shop/checkout/", "/academy/dashboard/",
)

STATIC_IMG = lambda name: settings.STATIC_URL.rstrip("/") + "/img/" + name


def plain(text):
    """Strip HTML tags and collapse whitespace."""
    return _WS.sub(" ", unescape(_TAG.sub(" ", text or ""))).strip()


def describe(text, limit=160):
    """Clean, length-limited meta description cut at a word boundary."""
    t = plain(text)
    if len(t) <= limit:
        return t
    cut = t[:limit].rsplit(" ", 1)[0].rstrip("،,.؛;:")
    return cut + "…"


def _base(request):
    return f"{request.scheme}://{request.get_host()}"


def _default_ld(base):
    return {
        "@context": "https://schema.org",
        "@type": "SportsClub",
        "name": SITE_NAME,
        "alternateName": "Khaleghi Boxing Club",
        "url": base + "/",
        "logo": base + STATIC_IMG("icon-512.png"),
        "description": SITE_DESC,
        "inLanguage": "fa-IR",
    }


def seo_meta(request):
    """Context processor: sensible SEO defaults for every page."""
    name = ""
    match = getattr(request, "resolver_match", None)
    if match:
        name = match.url_name or ""
    path = request.path or "/"
    title, desc = PAGES.get(name, (SITE_NAME, SITE_DESC))
    robots = "index, follow, max-image-preview:large"
    if name in NOINDEX_NAMES or path.startswith(NOINDEX_PREFIXES):
        robots = "noindex, nofollow"
    base = _base(request)
    canonical = base + path
    return {
        "seo": {
            "title": title,
            "description": desc,
            "robots": robots,
            "canonical": canonical,
            "type": "website",
            "image": base + STATIC_IMG("icon-512.png"),
            "site_name": SITE_NAME,
        },
        "seo_ld": json.dumps(_default_ld(base), ensure_ascii=False),
    }


def article_seo(request, article):
    """Meta + Article JSON-LD for one article."""
    base = _base(request)
    url = base + reverse("article", args=[article.slug])
    desc = describe(article.summary or article.body, 160) or article.title
    image = article.cover_url or ""
    if image and not image.startswith("http"):
        image = base + image
    ld = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": article.title[:110],
        "description": desc,
        "datePublished": article.published_at.isoformat(),
        "inLanguage": "fa-IR",
        "mainEntityOfPage": url,
        "author": {"@type": "Person" if article.author else "Organization",
                   "name": article.author or SITE_NAME},
        "publisher": {
            "@type": "Organization",
            "name": SITE_NAME,
            "logo": {"@type": "ImageObject", "url": base + STATIC_IMG("icon-512.png")},
        },
    }
    if image:
        ld["image"] = [image]
    return {
        "title": f"{article.title} — خالقی",
        "description": desc,
        "canonical": url,
        "type": "article",
        "image": image or (base + STATIC_IMG("icon-512.png")),
        "ld": json.dumps(ld, ensure_ascii=False),
        "published": article.published_at.isoformat(),
    }


def product_seo(request, product):
    """Meta + Product JSON-LD for one shop item (prices are in Toman -> Rial)."""
    base = _base(request)
    url = base + reverse("product", args=[product.slug])
    desc = describe(product.short or product.description or product.name, 160)
    image = product.image_url or ""
    if image and not image.startswith("http"):
        image = base + image
    ld = {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": product.name,
        "description": desc,
        "url": url,
        "offers": {
            "@type": "Offer",
            "price": str(int(product.price) * 10),  # Toman -> Rial
            "priceCurrency": "IRR",
            "availability": "https://schema.org/InStock" if product.stock > 0 else "https://schema.org/OutOfStock",
            "url": url,
        },
    }
    if image:
        ld["image"] = [image]
    if product.rating:
        ld["aggregateRating"] = {"@type": "AggregateRating",
                                 "ratingValue": str(product.rating), "reviewCount": 1}
    return {
        "title": f"{product.name} — فروشگاه خالقی",
        "description": desc or product.name,
        "canonical": url,
        "type": "product",
        "image": image or (base + STATIC_IMG("icon-512.png")),
        "ld": json.dumps(ld, ensure_ascii=False),
    }


def robots_txt(request):
    base = _base(request)
    lines = ["User-agent: *", "Allow: /"]
    for path in ("/admin/", "/accounts/", "/twin/", "/chat/", "/training/",
                 "/dashboard/", "/shop/cart/", "/shop/checkout/"):
        lines.append("Disallow: " + path)
    lines += ["", f"Sitemap: {base}/sitemap.xml", ""]
    return HttpResponse("\n".join(lines), content_type="text/plain; charset=utf-8")


def sitemap_xml(request):
    from content.models import Article
    from shop.models import Product

    base = _base(request)
    rows = []

    def add(name, priority="0.6", freq="weekly", lastmod=None, args=None):
        try:
            url = reverse(name, args=args or None)
        except Exception:
            return
        rows.append((url, priority, freq, lastmod))

    for name, priority in (
        ("home", "1.0"), ("academy", "0.8"), ("timetable", "0.8"),
        ("compare", "0.7"), ("plans", "0.7"), ("shop", "0.8"),
        ("articles", "0.8"), ("articles_scientific", "0.6"),
        ("articles_analysis", "0.6"), ("news", "0.7"),
        ("documents", "0.5"), ("guide", "0.6"), ("app_page", "0.6"), ("techniques", "0.7"), ("sources", "0.6"), ("system_intro", "0.6"), ("feedback", "0.4"),
    ):
        add(name, priority)
    for article in Article.objects.all():
        add("article", "0.7", "monthly", article.published_at, [article.slug])
    for product in Product.objects.all():
        add("product", "0.6", "weekly", None, [product.slug])

    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for url, priority, freq, lastmod in rows:
        lm = f"<lastmod>{lastmod.isoformat()}</lastmod>" if lastmod else ""
        out.append(f"  <url><loc>{base}{url}</loc>{lm}<changefreq>{freq}</changefreq><priority>{priority}</priority></url>")
    out.append("</urlset>")
    return HttpResponse("\n".join(out), content_type="application/xml")
