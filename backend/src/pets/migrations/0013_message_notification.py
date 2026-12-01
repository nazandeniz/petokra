from django.db import migrations, models
from django.utils.translation import gettext_lazy as _


class Migration(migrations.Migration):
    dependencies = [
        ("pets", "0012_post_visibility"),
    ]

    operations = [
        migrations.AlterField(
            model_name="notification",
            name="notification_type",
            field=models.CharField(
                choices=[
                    ("follow", _("started following you")),
                    ("like", _("liked your post")),
                    ("comment", _("commented on your post")),
                    ("message", _("sent you a message")),
                ],
                max_length=16,
                verbose_name=_("Notification type"),
            ),
        ),
    ]
