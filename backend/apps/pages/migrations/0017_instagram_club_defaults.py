from django.db import migrations, models

OLD_TITLE = "Die letzten drei Beiträge von Instagram."
NEW_TITLE = "Einblicke von Instagram"
PROFILE_URL = "https://www.instagram.com/clubzweisam/"


def apply_club_defaults(apps, schema_editor):
    LandingSettings = apps.get_model("pages", "LandingSettings")
    landing = LandingSettings.objects.filter(pk=1).first()
    if landing is not None:
        update_fields = []
        if not landing.instagram_profile_url.strip():
            landing.instagram_profile_url = PROFILE_URL
            update_fields.append("instagram_profile_url")
        if landing.instagram_title.strip() in {"", OLD_TITLE}:
            landing.instagram_title = NEW_TITLE
            update_fields.append("instagram_title")
        if update_fields:
            landing.save(update_fields=update_fields)

    InstagramConnection = apps.get_model("pages", "InstagramConnection")
    connection = InstagramConnection.objects.filter(pk=1).first()
    if connection is not None and not connection.account_username.strip():
        connection.account_username = "clubzweisam"
        connection.save(update_fields=["account_username"])


class Migration(migrations.Migration):

    dependencies = [
        ("pages", "0016_seed_instagram_and_privacy"),
    ]

    operations = [
        migrations.AlterField(
            model_name="instagramconnection",
            name="account_username",
            field=models.CharField(blank=True, default="clubzweisam", max_length=80),
        ),
        migrations.AlterField(
            model_name="landingsettings",
            name="instagram_profile_url",
            field=models.CharField(
                blank=True, default="https://www.instagram.com/clubzweisam/", max_length=300
            ),
        ),
        migrations.AlterField(
            model_name="landingsettings",
            name="instagram_title",
            field=models.CharField(default="Einblicke von Instagram", max_length=160),
        ),
        migrations.RunPython(apply_club_defaults, migrations.RunPython.noop),
    ]
