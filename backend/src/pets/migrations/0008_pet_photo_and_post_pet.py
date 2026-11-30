from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("pets", "0007_public_discovery"),
    ]

    operations = [
        migrations.AddField(
            model_name="pet",
            name="photo",
            field=models.ImageField(
                blank=True,
                null=True,
                upload_to="pets/%Y/%m/",
                verbose_name="Pet photo",
            ),
        ),
        migrations.AddField(
            model_name="post",
            name="pet",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="posts",
                to="pets.pet",
                verbose_name="Pet",
            ),
        ),
    ]
