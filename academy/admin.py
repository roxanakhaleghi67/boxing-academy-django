from django.contrib import admin
from .models import Term, Test, TestScore, Benchmark


class TestInline(admin.TabularInline):
    model = Test
    extra = 0


@admin.register(Term)
class TermAdmin(admin.ModelAdmin):
    list_display = ("code", "title", "kind", "order")
    list_filter = ("kind",)
    inlines = [TestInline]


@admin.register(Test)
class TestAdmin(admin.ModelAdmin):
    list_display = ("name", "term", "unit", "direction", "intl_standard", "olympic_record")
    list_filter = ("term",)


@admin.register(TestScore)
class TestScoreAdmin(admin.ModelAdmin):
    list_display = ("boxer", "test", "date", "value")
    list_filter = ("test__term",)
    search_fields = ("boxer__user__username",)


@admin.register(Benchmark)
class BenchmarkAdmin(admin.ModelAdmin):
    list_display = ("title", "metric", "unit", "amateur_standard", "elite_standard", "olympic_reference")
