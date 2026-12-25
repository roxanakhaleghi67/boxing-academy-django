from django.db import migrations

ROLES = [
    ("athlete", "ورزشکار"),
    ("coach", "مربی"),
    ("head_coach", "سر مربی"),
    ("assistant_coach", "کمک مربی"),
    ("admin", "ادمین"),
]


def seed(apps, schema_editor):
    Role = apps.get_model("accounts", "Role")
    User = apps.get_model("accounts", "User")
    made = {}
    for name, label in ROLES:
        made[name], _ = Role.objects.get_or_create(name=name)
    # Keep the people who already exist usable: no one is locked out by the new
    # approval step. Superusers become admins and head coaches.
    for user in User.objects.all():
        if user.is_superuser:
            user.roles.add(made["admin"], made["head_coach"])
        else:
            user.roles.add(made["athlete"])
        user.access_approved = True
        user.phone_verified = True
        user.save(update_fields=["access_approved", "phone_verified"])


def unseed(apps, schema_editor):
    apps.get_model("accounts", "Role").objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [("accounts", "0003_phoneverification_role_remove_user_role_and_more")]
    operations = [migrations.RunPython(seed, unseed)]
