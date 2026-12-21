from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("pages", "0012_landingfaq_and_index_public_pages"),
    ]

    operations = [
        migrations.AlterField(
            model_name="landingsettings",
            name="primary_cta_url",
            field=models.CharField(default="/registrieren/", max_length=300),
        ),
    ]
