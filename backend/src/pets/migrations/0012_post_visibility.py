from django.db import migrations, models
from django.utils.translation import gettext_lazy as _


class Migration(migrations.Migration):
    dependencies = [("pets", "0011_userblock")]

    operations = [
        migrations.AddField(
            model_name="post",
            name="visibility",
            field=models.CharField(
                choices=[("public", _("Public")), ("followers", _("Followers only"))],
                db_index=True,
                default="public",
                max_length=12,
                verbose_name=_("Post visibility"),
            ),
        ),
    ]
