from django.db import migrations

MODULES = (
    "lounge",
    "roulette",
    "vitrine",
    "wishes",
    "playbook",
    "feed",
    "deep_talk",
    "points",
    "calendar",
    "messages",
    "gallery",
    "insights",
    "moments",
)
ROLES = ("owner", "moderator", "advisor", "mediator", "guest")
DEFAULTS = {
    "owner": set(MODULES),
    "moderator": {"lounge", "feed"},
    "advisor": {"lounge", "deep_talk"},
    "mediator": {"lounge", "deep_talk"},
    "guest": {"lounge"},
}


def seed_role_permissions(apps, schema_editor):
    Clubroom = apps.get_model("clubroom", "Clubroom")
    ClubroomRolePermission = apps.get_model("clubroom", "ClubroomRolePermission")
    Membership = apps.get_model("clubroom", "Membership")

    rows = []
    for clubroom in Clubroom.objects.all():
        for role in ROLES:
            for module in MODULES:
                rows.append(
                    ClubroomRolePermission(
                        clubroom=clubroom,
                        role=role,
                        module=module,
                        allowed=module in DEFAULTS[role],
                    )
                )
    ClubroomRolePermission.objects.bulk_create(rows, ignore_conflicts=True)
    Membership.objects.update(module_permissions={})


def unseed_role_permissions(apps, schema_editor):
    ClubroomRolePermission = apps.get_model("clubroom", "ClubroomRolePermission")
    ClubroomRolePermission.objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [
        ("clubroom", "0003_clubroomrolepermission"),
    ]

    operations = [
        migrations.RunPython(seed_role_permissions, unseed_role_permissions),
    ]
