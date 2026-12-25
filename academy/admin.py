from django.contrib import admin

from .models import Benchmark, Term, Test, TestScore, TestSheet


class TestInline(admin.TabularInline):
    model = Test
    extra = 0
    fields = ("name", "unit", "direction", "intl_standard", "olympic_record", "max_score")


@admin.register(Term)
class TermAdmin(admin.ModelAdmin):
    list_display = ("code", "title", "kind", "order")
    list_filter = ("kind",)
    list_editable = ("order",)
    search_fields = ("code", "title")
    inlines = [TestInline]


@admin.register(Test)
class TestAdmin(admin.ModelAdmin):
    list_display = ("name", "term", "unit", "direction", "intl_standard", "olympic_record", "is_sample_data")
    list_filter = ("term", "direction", "is_sample_data")
    search_fields = ("name", "term__code", "term__title")


@admin.register(TestScore)
class TestScoreAdmin(admin.ModelAdmin):
    list_display = ("boxer", "test", "date", "value")
    list_filter = ("test__term", "test")
    search_fields = ("boxer__user__username", "boxer__user__display_name", "test__name")
    date_hierarchy = "date"
    autocomplete_fields = ("boxer", "test")


@admin.register(Benchmark)
class BenchmarkAdmin(admin.ModelAdmin):
    list_display = ("title", "metric", "unit", "amateur_standard", "elite_standard", "olympic_reference")
    list_filter = ("metric", "direction")
    search_fields = ("title",)


@admin.register(TestSheet)
class TestSheetAdmin(admin.ModelAdmin):
    list_display = ("boxer", "created_at", "uploaded_by")
    search_fields = ("boxer__user__username",)
