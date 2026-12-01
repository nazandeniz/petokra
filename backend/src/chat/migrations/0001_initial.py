from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(
            name="Conversation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("user_one", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="chat_conversations_one", to=settings.AUTH_USER_MODEL)),
                ("user_two", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="chat_conversations_two", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-updated_at"], "indexes": [models.Index(fields=["user_one", "-updated_at"], name="chat_conv_user1_updated_idx"), models.Index(fields=["user_two", "-updated_at"], name="chat_conv_user2_updated_idx")]},
        ),
        migrations.AddConstraint(model_name="conversation", constraint=models.UniqueConstraint(fields=("user_one", "user_two"), name="unique_direct_conversation")),
        migrations.AddConstraint(model_name="conversation", constraint=models.CheckConstraint(condition=models.Q(("user_one__lt", models.F("user_two"))), name="conversation_users_are_distinct_ordered")),
        migrations.CreateModel(
            name="Message",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("body", models.TextField(max_length=2000, verbose_name="Message")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("read_at", models.DateTimeField(blank=True, null=True)),
                ("conversation", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="messages", to="chat.conversation")),
                ("sender", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="sent_chat_messages", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["created_at", "pk"], "indexes": [models.Index(fields=["conversation", "created_at"], name="chat_msg_conv_created_idx"), models.Index(fields=["conversation", "read_at"], name="chat_msg_conv_read_idx")]},
        ),
    ]
