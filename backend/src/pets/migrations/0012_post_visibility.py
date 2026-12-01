from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("pets", "0011_userblock")]

    operations = [
        migrations.AddField(
            model_name="post",
            name="visibility",
            field=models.CharField(
                choices=[("public", "Public"), ("followers", "Followers only")],
                db_index=True,
                default="public",
                max_length=12,
                verbose_name="Post visibility",
            ),
        ),
    ]
