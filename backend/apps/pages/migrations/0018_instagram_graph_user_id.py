from django.db import migrations, models


def set_club_instagram_user_id(apps, schema_editor):
    InstagramConnection = apps.get_model("pages", "InstagramConnection")
    connection = InstagramConnection.objects.filter(pk=1).first()
    if connection is not None and not connection.instagram_user_id.strip():
        connection.instagram_user_id = "17841467304059839"
        connection.save(update_fields=["instagram_user_id"])


class Migration(migrations.Migration):

    dependencies = [
        ("pages", "0017_instagram_club_defaults"),
    ]

    operations = [
        migrations.AddField(
            model_name="instagramconnection",
            name="instagram_user_id",
            field=models.CharField(
                blank=True,
                help_text=(
                    "Nur für Facebook-Graph-Tokens (System User): die numerische "
                    "Instagram-Business-ID. Für Instagram-Login-Tokens leer lassen."
                ),
                max_length=64,
            ),
        ),
        migrations.AlterField(
            model_name="instagramconnection",
            name="token_expires_at",
            field=models.DateTimeField(
                blank=True,
                help_text=(
                    "Nur für Instagram-Login-Tokens. Bei Facebook-Graph-System-User-Tokens "
                    "leer lassen."
                ),
                null=True,
            ),
        ),
        migrations.RunPython(set_club_instagram_user_id, migrations.RunPython.noop),
    ]
