from django.db import migrations


def seed(apps, schema_editor):
    Clubroom = apps.get_model("clubroom", "Clubroom")
    permission_model = apps.get_model("clubroom", "ClubroomRolePermission")
    rows = []
    for clubroom in Clubroom.objects.all():
        for role in ("owner", "moderator", "advisor", "mediator", "guest"):
            rows.append(
                permission_model(
                    clubroom=clubroom,
                    role=role,
                    module="gratitude",
                    allowed=role == "owner",
                )
            )
    permission_model.objects.bulk_create(rows, ignore_conflicts=True)


class Migration(migrations.Migration):
    dependencies = [
        ("clubroom", "0006_seed_capsules_permission"),
    ]

    operations = [
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
