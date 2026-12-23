from django.contrib import admin

from .models import Article, Document, Feedback, NewsItem


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    list_display = ("title", "kind", "author", "published_at", "is_featured")
    list_filter = ("kind", "is_featured", "published_at")
    list_editable = ("is_featured",)
    search_fields = ("title", "summary", "body")
    prepopulated_fields = {"slug": ("title",)}
    date_hierarchy = "published_at"


@admin.register(NewsItem)
class NewsItemAdmin(admin.ModelAdmin):
    list_display = ("title", "source_name", "published_at", "is_pinned")
    list_filter = ("is_pinned", "published_at")
    list_editable = ("is_pinned",)
    search_fields = ("title", "body", "source_name")
    date_hierarchy = "published_at"


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "kind", "url")
    list_filter = ("kind",)
    search_fields = ("title", "description", "body")


@admin.register(Feedback)
class FeedbackAdmin(admin.ModelAdmin):
    list_display = ("kind", "name", "email", "created_at", "is_reviewed")
    list_filter = ("kind", "is_reviewed", "created_at")
    list_editable = ("is_reviewed",)
    search_fields = ("name", "email", "message")
    date_hierarchy = "created_at"
