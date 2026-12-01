from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("playbook", "0004_secretmission"),
    ]

    operations = [
        migrations.AddField(
            model_name="challenge",
            name="is_active",
            field=models.BooleanField(default=True),
        ),
    ]
