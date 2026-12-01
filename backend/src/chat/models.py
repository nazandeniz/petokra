from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils.translation import gettext_lazy as _


class Conversation(models.Model):
    """A private one-to-one conversation. user_one_id is always the smaller ID."""
    user_one = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name="chat_conversations_one",
    )
    user_two = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name="chat_conversations_two",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        constraints = [
            models.UniqueConstraint(fields=["user_one", "user_two"], name="unique_direct_conversation"),
            models.CheckConstraint(condition=Q(user_one__lt=F("user_two")), name="conversation_users_are_distinct_ordered"),
        ]
        indexes = [models.Index(fields=["user_one", "-updated_at"], name="chat_conv_user1_updated_idx"), models.Index(fields=["user_two", "-updated_at"], name="chat_conv_user2_updated_idx")]

    def save(self, *args, **kwargs):
        if self.user_one_id and self.user_two_id and self.user_one_id > self.user_two_id:
            self.user_one_id, self.user_two_id = self.user_two_id, self.user_one_id
        super().save(*args, **kwargs)

    def other_user(self, user):
        return self.user_two if self.user_one_id == user.pk else self.user_one

    def __str__(self):
        return f"{self.user_one} ↔ {self.user_two}"


class Message(models.Model):
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="sent_chat_messages")
    body = models.TextField(_("Message"), max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at", "pk"]
        indexes = [models.Index(fields=["conversation", "created_at"], name="chat_msg_conv_created_idx"), models.Index(fields=["conversation", "read_at"], name="chat_msg_conv_read_idx")]

    def __str__(self):
        return f"{self.sender}: {self.body[:40]}"
