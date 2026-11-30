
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

    TYPE_CHOICES = [
        (TYPE_FOLLOW, _("started following you")),
        (TYPE_LIKE, _("liked your post")),
        (TYPE_COMMENT, _("commented on your post")),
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
