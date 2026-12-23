from django.contrib import admin
from .models import Article, NewsItem, Document, Feedback


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    list_display = ("title", "kind", "author", "published_at", "is_featured")
    list_filter = ("kind", "is_featured")
    prepopulated_fields = {"slug": ("title",)}


@admin.register(NewsItem)
class NewsItemAdmin(admin.ModelAdmin):
    list_display = ("title", "source_name", "published_at", "is_pinned")
    list_filter = ("is_pinned",)


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "kind")
    list_filter = ("kind",)


@admin.register(Feedback)
class FeedbackAdmin(admin.ModelAdmin):
    list_display = ("kind", "name", "created_at", "is_reviewed")
    list_filter = ("kind", "is_reviewed")
