from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("messaging", "0002_alter_message_kind"),
    ]

    operations = [
        migrations.AddField(
            model_name="message",
            name="link_path",
            field=models.CharField(blank=True, max_length=255),
        ),
        migrations.AddField(
            model_name="message",
            name="link_label",
            field=models.CharField(blank=True, max_length=80),
        ),
    ]
