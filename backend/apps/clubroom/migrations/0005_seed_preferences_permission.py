from django.db import migrations


def seed(apps, schema_editor):
    Clubroom = apps.get_model("clubroom", "Clubroom")
    role_permission_model = apps.get_model("clubroom", "ClubroomRolePermission")
    rows = []
    for clubroom in Clubroom.objects.all():
        for role in ("owner", "moderator", "advisor", "mediator", "guest"):
            rows.append(
                role_permission_model(
                    clubroom=clubroom,
                    role=role,
                    module="preferences",
                    allowed=role == "owner",
                )
            )
    role_permission_model.objects.bulk_create(rows, ignore_conflicts=True)


class Migration(migrations.Migration):
    dependencies = [
        ("clubroom", "0004_seed_role_permissions"),
    ]

    operations = [
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
