import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("clubroom", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="ContentBatch",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("content_type", models.CharField(max_length=64)),
                ("module", models.CharField(max_length=32)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("running", "Läuft"),
                            ("succeeded", "Erfolgreich"),
                            ("partial", "Teilweise erfolgreich"),
                            ("failed", "Fehlgeschlagen"),
                        ],
                        default="running",
                        max_length=16,
                    ),
                ),
                ("requested_count", models.PositiveSmallIntegerField(default=0)),
                ("created_count", models.PositiveSmallIntegerField(default=0)),
                ("rejected_count", models.PositiveSmallIntegerField(default=0)),
                ("provider", models.CharField(blank=True, max_length=64)),
                ("model_name", models.CharField(blank=True, max_length=128)),
                ("prompt_version", models.CharField(blank=True, max_length=32)),
                ("params", models.JSONField(blank=True, default=dict)),
                ("error_summary", models.TextField(blank=True)),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="content_batches",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "Content-Batch",
                "verbose_name_plural": "Content-Batches",
                "ordering": ["-created_at", "-id"],
            },
        ),
        migrations.CreateModel(
            name="ContentDraft",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("content_type", models.CharField(max_length=64)),
                ("module", models.CharField(max_length=32)),
                ("payload", models.JSONField(blank=True, default=dict)),
                ("normalized_text", models.TextField(blank=True)),
                ("dedupe_key", models.CharField(db_index=True, max_length=64)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("pending", "Zur Prüfung"),
                            ("published", "Freigegeben"),
                            ("rejected", "Abgelehnt"),
                            ("duplicate", "Duplikat"),
                            ("failed", "Fehlgeschlagen"),
                        ],
                        default="pending",
                        max_length=16,
                    ),
                ),
                ("review_note", models.TextField(blank=True)),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("published_model", models.CharField(blank=True, max_length=128)),
                ("published_object_id", models.PositiveBigIntegerField(blank=True, null=True)),
                (
                    "batch",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="drafts",
                        to="content_studio.contentbatch",
                    ),
                ),
                (
                    "reviewed_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="reviewed_content_drafts",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "Content-Vorschlag",
                "verbose_name_plural": "Content-Vorschläge",
                "ordering": ["-created_at", "-id"],
                "indexes": [
                    models.Index(
                        fields=["content_type", "status"],
                        name="content_stu_content_942143_idx",
                    ),
                    models.Index(fields=["dedupe_key"], name="content_stu_dedupe__781bd9_idx"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("status__in", ["pending", "published"])),
                        fields=("content_type", "dedupe_key"),
                        name="unique_active_content_draft",
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="ContentUsage",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("content_type", models.CharField(max_length=64)),
                ("object_id", models.PositiveBigIntegerField()),
                ("used_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("period_key", models.CharField(blank=True, default="", max_length=32)),
                ("context", models.CharField(blank=True, max_length=64)),
                (
                    "clubroom",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="content_usages",
                        to="clubroom.clubroom",
                    ),
                ),
            ],
            options={
                "verbose_name": "Content-Nutzung",
                "verbose_name_plural": "Content-Nutzungen",
                "ordering": ["-used_at", "-id"],
                "indexes": [
                    models.Index(
                        fields=["clubroom", "content_type", "used_at"],
                        name="content_stu_clubroo_77a70f_idx",
                    )
                ],
                "constraints": [
                    models.UniqueConstraint(
                        condition=~models.Q(("period_key", "")),
                        fields=("clubroom", "content_type", "period_key"),
                        name="unique_content_usage_period",
                    )
                ],
            },
        ),
    ]
