import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("pets", "0009_notification"),
    ]

    operations = [
        migrations.CreateModel(
            name="Report",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "reason",
                    models.CharField(
                        choices=[
                            ("spam", "Spam or misleading content"),
                            ("harassment", "Harassment or bullying"),
                            ("inappropriate", "Inappropriate content"),
                            ("fake_account", "Fake or impersonation account"),
                            ("animal_welfare", "Animal safety or welfare concern"),
                            ("other", "Other"),
                        ],
                        max_length=24,
                        verbose_name="Reason",
                    ),
                ),
                (
                    "description",
                    models.TextField(
                        blank=True,
                        max_length=1000,
                        verbose_name="Additional details",
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("pending", "Pending review"),
                            ("reviewing", "Under review"),
                            ("resolved", "Action taken"),
                            ("dismissed", "No action needed"),
                        ],
                        default="pending",
                        max_length=16,
                        verbose_name="Status",
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="Submitted at")),
                ("reviewed_at", models.DateTimeField(blank=True, null=True, verbose_name="Reviewed at")),
                (
                    "reporter",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="petokra_reports_submitted",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="Reporter",
                    ),
                ),
                (
                    "reviewed_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="petokra_reports_reviewed",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="Reviewed by",
                    ),
                ),
                (
                    "target_post",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="user_reports",
                        to="pets.post",
                        verbose_name="Reported post",
                    ),
                ),
                (
                    "target_user",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="petokra_reports_received",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="Reported user",
                    ),
                ),
            ],
            options={
                "ordering": ["-created_at"],
            },
        ),
        migrations.AddIndex(
            model_name="report",
            index=models.Index(
                fields=["status", "-created_at"],
                name="pets_report_status_created_idx",
            ),
        ),
        migrations.AddIndex(
            model_name="report",
            index=models.Index(
                fields=["reporter", "-created_at"],
                name="pets_report_reporter_created_idx",
            ),
        ),
        migrations.AddConstraint(
            model_name="report",
            constraint=models.CheckConstraint(
                condition=models.Q(("target_post__isnull", True), ("target_user__isnull", True))
                | models.Q(("target_post__isnull", True), ("target_user__isnull", False))
                | models.Q(("target_post__isnull", False), ("target_user__isnull", True)),
                name="report_single_target",
            ),
        ),
        migrations.AddConstraint(
            model_name="report",
            constraint=models.CheckConstraint(
                condition=models.Q(("target_user__isnull", True))
                | ~models.Q(("reporter", models.F("target_user"))),
                name="report_no_self_user",
            ),
        ),
        migrations.AddConstraint(
            model_name="report",
            constraint=models.UniqueConstraint(
                condition=models.Q(
                    ("status__in", ["pending", "reviewing"]),
                    ("target_user__isnull", False),
                ),
                fields=("reporter", "target_user"),
                name="unique_active_user_report",
            ),
        ),
        migrations.AddConstraint(
            model_name="report",
            constraint=models.UniqueConstraint(
                condition=models.Q(
                    ("status__in", ["pending", "reviewing"]),
                    ("target_post__isnull", False),
                ),
                fields=("reporter", "target_post"),
                name="unique_active_post_report",
            ),
        ),
    ]
