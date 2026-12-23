from django.contrib import admin

from .models import NutritionMeal, NutritionPlan, TrainingDay, TrainingPlan


class TrainingDayInline(admin.TabularInline):
    model = TrainingDay
    extra = 0
    fields = ("day", "focus", "detail", "order")


@admin.register(TrainingPlan)
class TrainingPlanAdmin(admin.ModelAdmin):
    list_display = ("boxer", "title", "week_start", "status", "coach", "approved_at")
    list_filter = ("status", "week_start")
    search_fields = ("boxer__user__username", "boxer__user__display_name", "title")
    date_hierarchy = "week_start"
    readonly_fields = ("created_at", "approved_at")
    autocomplete_fields = ("boxer", "coach")
    inlines = [TrainingDayInline]


class NutritionMealInline(admin.TabularInline):
    model = NutritionMeal
    extra = 0
    fields = ("name", "items", "kcal", "order")


@admin.register(NutritionPlan)
class NutritionPlanAdmin(admin.ModelAdmin):
    list_display = ("boxer", "title", "status", "kcal", "protein_g", "coach")
    list_filter = ("status",)
    search_fields = ("boxer__user__username", "boxer__user__display_name", "title")
    autocomplete_fields = ("boxer", "coach")
    inlines = [NutritionMealInline]
