
from django.contrib import admin
from django.utils.translation import gettext_lazy as _

from .models import Notification, Pet, Post, Report


@admin.register(Pet)
class PetAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "species", "owner", "created_at")
    list_filter = ("species", "created_at")
    search_fields = ("name", "breed", "owner__username")
    list_select_related = ("owner",)


@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    list_display = ("id", "author", "visibility", "created_at")
    list_filter = ("visibility", "created_at")
    search_fields = ("author__username", "caption")
    list_select_related = ("author",)


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "recipient",
        "actor",
        "notification_type",
        "post",
        "read_at",
        "created_at",
    )
    list_filter = ("notification_type", "read_at", "created_at")
    search_fields = ("recipient__username", "actor__username")
    list_select_related = ("recipient", "actor", "post")
    readonly_fields = ("created_at",)


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "target_summary",
        "reason",
        "status",
        "created_at",
        "reviewed_by",
    )
    list_filter = ("status", "reason", "created_at")
    search_fields = (
        "reporter__username",
        "target_user__username",
        "target_post__caption",
        "description",
    )
    list_select_related = ("reporter", "target_user", "target_post", "reviewed_by")
    readonly_fields = (
        "reporter",
        "target_user",
        "target_post",
        "reason",
        "description",
        "created_at",
        "reviewed_at",
        "reviewed_by",
    )
    actions = ("mark_reviewing", "resolve_reports", "dismiss_reports")

    @admin.display(description=_("Reported content"))
    def target_summary(self, obj):
        if obj.target_user_id:
            return f"@{obj.target_user.username}"
        if obj.target_post_id:
            return _("Post #%(post_id)s") % {"post_id": obj.target_post_id}
        return _("Deleted content")

    @admin.action(description=_("Mark selected reports as under review"))
    def mark_reviewing(self, request, queryset):
        from django.utils import timezone

        queryset.update(
            status=Report.STATUS_REVIEWING,
            reviewed_by=request.user,
            reviewed_at=timezone.now(),
        )

    @admin.action(description=_("Mark selected reports as action taken"))
    def resolve_reports(self, request, queryset):
        from django.utils import timezone

        queryset.update(
            status=Report.STATUS_RESOLVED,
            reviewed_by=request.user,
            reviewed_at=timezone.now(),
        )

    @admin.action(description=_("Dismiss selected reports"))
    def dismiss_reports(self, request, queryset):
        from django.utils import timezone

        queryset.update(
            status=Report.STATUS_DISMISSED,
            reviewed_by=request.user,
            reviewed_at=timezone.now(),
        )
