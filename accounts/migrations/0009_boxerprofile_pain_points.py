from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0008_boxerprofile_trend_analysis_boxerprofile_trend_at_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="boxerprofile",
            name="pain_points",
            field=models.CharField(blank=True, max_length=200, verbose_name="نقاط درد ثبت‌شده"),
        ),
    ]
