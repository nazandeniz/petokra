# Add opt-in public pet discovery fields after the social feature migrations.
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("pets", "0006_follow"),
    ]

    operations = [
        migrations.AddField(
            model_name="pet",
            name="bio",
            field=models.CharField(blank=True, max_length=280, verbose_name="Bio"),
        ),
        migrations.AddField(
            model_name="pet",
            name="city",
            field=models.CharField(blank=True, max_length=100, verbose_name="City"),
        ),
        migrations.AddField(
            model_name="pet",
            name="is_public",
            field=models.BooleanField(default=False, verbose_name="Public profile"),
        ),
        migrations.AddIndex(
            model_name="pet",
            index=models.Index(
                fields=["is_public", "species", "-created_at"],
                name="pets_pet_is_publ_2be9cc_idx",
            ),
        ),
        migrations.AddIndex(
            model_name="pet",
            index=models.Index(
                fields=["is_public", "city"],
                name="pets_pet_is_publ_0a7ca0_idx",
            ),
        ),
    ]
