from django.contrib import admin
from .models import TrainingPlan, TrainingDay, NutritionPlan, NutritionMeal


class TrainingDayInline(admin.TabularInline):
    model = TrainingDay
    extra = 0


@admin.register(TrainingPlan)
class TrainingPlanAdmin(admin.ModelAdmin):
    list_display = ("boxer", "title", "week_start", "status", "coach")
    list_filter = ("status",)
    inlines = [TrainingDayInline]


class NutritionMealInline(admin.TabularInline):
    model = NutritionMeal
    extra = 0


@admin.register(NutritionPlan)
class NutritionPlanAdmin(admin.ModelAdmin):
    list_display = ("boxer", "title", "status", "kcal", "coach")
    list_filter = ("status",)
    inlines = [NutritionMealInline]
