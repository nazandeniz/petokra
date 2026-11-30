
from django.contrib import admin

from .models import Notification, Pet


@admin.register(Pet)
class PetAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "species", "owner", "created_at")
    list_filter = ("species", "created_at")
    search_fields = ("name", "breed", "owner__username")
    list_select_related = ("owner",)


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
