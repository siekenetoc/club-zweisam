from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("points", "0002_seed_rewards"),
    ]

    operations = [
        migrations.AddField(
            model_name="reward",
            name="is_active",
            field=models.BooleanField(default=True),
        ),
    ]
