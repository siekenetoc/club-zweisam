from django.db import migrations

STAND_PARAGRAPH = "<p><strong>Stand:</strong> 30. November 2026</p>"


def remove_duplicate_stand(apps, schema_editor):
    StaticPage = apps.get_model("pages", "StaticPage")
    for page in StaticPage.objects.all():
        if STAND_PARAGRAPH not in page.content_html:
            continue
        page.content_html = page.content_html.replace(STAND_PARAGRAPH, "").rstrip()
        page.save()


class Migration(migrations.Migration):
    dependencies = [
        ("pages", "0007_legal_texts"),
    ]

    operations = [
        migrations.RunPython(remove_duplicate_stand, migrations.RunPython.noop),
    ]
