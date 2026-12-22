from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("lounge", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="checkin",
            name="source",
            field=models.CharField(
                choices=[
                    ("daily", "Täglicher Check-in"),
                    ("onboarding", "Startwert aus dem Onboarding"),
                ],
                default="daily",
                max_length=16,
            ),
        ),
    ]
