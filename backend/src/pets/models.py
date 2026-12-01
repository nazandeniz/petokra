
from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _
from django.core.validators import FileExtensionValidator
from django.db.models import F, Q

class Pet(models.Model):
    SPECIES_CHOICES = [
        ("cat", _("Cat")),
        ("dog", _("Dog")),
        ("bird", _("Bird")),
        ("other", _("Other")),
    ]

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="pets",
    )

    name = models.CharField(
        _("Name"),
        max_length=100,
    )

    species = models.CharField(
        _("Species"),
        max_length=20,
        choices=SPECIES_CHOICES,
    )

    breed = models.CharField(
        _("Breed"),
        max_length=100,
        blank=True,
    )

    birth_date = models.DateField(
        _("Birth date"),
        null=True,
        blank=True,
    )

    photo_url = models.URLField(
        _("Photo URL"),
        blank=True,
    )

    photo = models.ImageField(
        _("Pet photo"),
        upload_to="pets/%Y/%m/",
        blank=True,
        null=True,
    )

    notes = models.TextField(
        _("Notes"),
        blank=True,
    )
    bio = models.CharField(_("Bio"), max_length=280, blank=True)
    city = models.CharField(_("City"), max_length=100, blank=True)
    is_public = models.BooleanField(_("Public profile"), default=False)

    created_at = models.DateTimeField(
        _("Created at"),
        auto_now_add=True,
    )

    class Meta:
        indexes = [
            models.Index(
                fields=["is_public", "species", "-created_at"],
                name="pets_pet_is_publ_2be9cc_idx",
            ),
            models.Index(
                fields=["is_public", "city"],
                name="pets_pet_is_publ_0a7ca0_idx",
            ),
        ]

    def __str__(self):
        return f"{self.name} ({self.get_species_display()})"


    
class Post(models.Model):
    VISIBILITY_PUBLIC = "public"
    VISIBILITY_FOLLOWERS = "followers"
    VISIBILITY_CHOICES = [
        (VISIBILITY_PUBLIC, _("Public")),
        (VISIBILITY_FOLLOWERS, _("Followers only")),
    ]

    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="posts",
    )

    pet = models.ForeignKey(
        "pets.Pet",
        on_delete=models.SET_NULL,
        related_name="posts",
        blank=True,
        null=True,
        verbose_name=_("Pet"),
    )

    image = models.ImageField(
        _("Photo"),
        upload_to="posts/%Y/%m/",
        blank=True,
        null=True,
    )

    video = models.FileField(
        _("Video"),
        upload_to="videos/%Y/%m/",
        blank=True,
        null=True,
        validators=[FileExtensionValidator(["mp4", "webm"])],
    )

    caption = models.TextField(
        _("Caption"),
        max_length=2000,
        blank=True,
    )

    visibility = models.CharField(
        _("Post visibility"),
        max_length=12,
        choices=VISIBILITY_CHOICES,
        default=VISIBILITY_PUBLIC,
        db_index=True,
    )

    created_at = models.DateTimeField(
        _("Created at"),
        auto_now_add=True,
    )

    def __str__(self):
        return f"{self.author} - {self.created_at:%Y-%m-%d %H:%M}"

    class Meta:
        verbose_name = _("Post")
        verbose_name_plural = _("Posts")
        ordering = ["-created_at"]
 
class Like(models.Model):
    post = models.ForeignKey(
        Post,
        on_delete=models.CASCADE,
        related_name="likes",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="petokra_likes",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["post", "user"],
                name="unique_like_per_user_post",
            )
        ]

    def __str__(self):
        return f"{self.user} - {self.post_id}"


class Comment(models.Model):
    post = models.ForeignKey(
        Post,
        on_delete=models.CASCADE,
        related_name="comments",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="petokra_comments",
    )
    text = models.TextField(max_length=1000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.author}: {self.text[:50]}"


    
class Follow(models.Model):
    follower = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="following_relationships",
    )

    following = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="follower_relationships",
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["follower", "following"],
                name="unique_user_follow",
            ),
            models.CheckConstraint(
                condition=~Q(follower=F("following")),
                name="prevent_self_follow",
            ),
        ]

    def __str__(self):
        return f"{self.follower} follows {self.following}"


class Notification(models.Model):
    TYPE_FOLLOW = "follow"
    TYPE_LIKE = "like"
    TYPE_COMMENT = "comment"
    TYPE_MESSAGE = "message"

    TYPE_CHOICES = [
        (TYPE_FOLLOW, _("started following you")),
        (TYPE_LIKE, _("liked your post")),
        (TYPE_COMMENT, _("commented on your post")),
        (TYPE_MESSAGE, _("sent you a message")),
    ]

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="petokra_notifications",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="petokra_notifications_sent",
    )
    notification_type = models.CharField(
        _("Notification type"),
        max_length=16,
        choices=TYPE_CHOICES,
    )
    post = models.ForeignKey(
        Post,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="notifications",
    )
    comment = models.ForeignKey(
        Comment,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="notifications",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["recipient", "read_at", "-created_at"],
                name="pets_notif_rec_read_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=~Q(recipient=F("actor")),
                name="prevent_self_notification",
            ),
        ]

    def __str__(self):
        return f"{self.actor} -> {self.recipient}: {self.notification_type}"


class Report(models.Model):
    REASON_SPAM = "spam"
    REASON_HARASSMENT = "harassment"
    REASON_INAPPROPRIATE = "inappropriate"
    REASON_FAKE_ACCOUNT = "fake_account"
    REASON_ANIMAL_WELFARE = "animal_welfare"
    REASON_OTHER = "other"

    REASON_CHOICES = [
        (REASON_SPAM, _("Spam or misleading content")),
        (REASON_HARASSMENT, _("Harassment or bullying")),
        (REASON_INAPPROPRIATE, _("Inappropriate content")),
        (REASON_FAKE_ACCOUNT, _("Fake or impersonation account")),
        (REASON_ANIMAL_WELFARE, _("Animal safety or welfare concern")),
        (REASON_OTHER, _("Other")),
    ]

    STATUS_PENDING = "pending"
    STATUS_REVIEWING = "reviewing"
    STATUS_RESOLVED = "resolved"
    STATUS_DISMISSED = "dismissed"

    STATUS_CHOICES = [
        (STATUS_PENDING, _("Pending review")),
        (STATUS_REVIEWING, _("Under review")),
        (STATUS_RESOLVED, _("Action taken")),
        (STATUS_DISMISSED, _("No action needed")),
    ]

    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="petokra_reports_submitted",
        verbose_name=_("Reporter"),
    )
    target_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="petokra_reports_received",
        verbose_name=_("Reported user"),
    )
    target_post = models.ForeignKey(
        Post,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="user_reports",
        verbose_name=_("Reported post"),
    )
    reason = models.CharField(
        _("Reason"),
        max_length=24,
        choices=REASON_CHOICES,
    )
    description = models.TextField(
        _("Additional details"),
        max_length=1000,
        blank=True,
    )
    status = models.CharField(
        _("Status"),
        max_length=16,
        choices=STATUS_CHOICES,
        default=STATUS_PENDING,
    )
    created_at = models.DateTimeField(_("Submitted at"), auto_now_add=True)
    reviewed_at = models.DateTimeField(_("Reviewed at"), null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="petokra_reports_reviewed",
        verbose_name=_("Reviewed by"),
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["status", "-created_at"],
                name="pets_report_status_created_idx",
            ),
            models.Index(
                fields=["reporter", "-created_at"],
                name="pets_reporter_created_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(target_user__isnull=True) | Q(target_post__isnull=True),
                name="report_at_most_one_target",
            ),
            models.CheckConstraint(
                condition=Q(target_user__isnull=True) | ~Q(reporter=F("target_user")),
                name="report_no_self_user",
            ),
            models.UniqueConstraint(
                fields=["reporter", "target_user"],
                condition=Q(
                    target_user__isnull=False,
                    status__in=["pending", "reviewing"],
                ),
                name="unique_active_user_report",
            ),
            models.UniqueConstraint(
                fields=["reporter", "target_post"],
                condition=Q(
                    target_post__isnull=False,
                    status__in=["pending", "reviewing"],
                ),
                name="unique_active_post_report",
            ),
        ]

    def __str__(self):
        target = self.target_user or self.target_post or _("Deleted target")
        return f"{self.reporter} -> {target}: {self.get_reason_display()}"


class UserBlock(models.Model):
    """A one-way block; visibility checks apply in both directions."""

    blocker = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="blocks_created",
    )
    blocked = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="blocks_received",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["blocker", "blocked"], name="unique_user_block"),
            models.CheckConstraint(
                condition=~Q(blocker=F("blocked")),
                name="prevent_self_block",
            ),
        ]
        indexes = [
            models.Index(fields=["blocker", "blocked"], name="pets_block_pair_idx"),
        ]

    def __str__(self):
        return f"{self.blocker} blocked {self.blocked}"
