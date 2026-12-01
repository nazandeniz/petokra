"""Shared visibility helpers for one-way user blocks.

A block is stored in one direction, but product visibility is mutual:
either participant stops seeing the other participant's social content.
"""
from django.db.models import Q

from .models import UserBlock


def blocked_user_ids(user):
    if not getattr(user, "is_authenticated", False):
        return set()

    relationships = UserBlock.objects.filter(
        Q(blocker=user) | Q(blocked=user)
    ).values_list("blocker_id", "blocked_id")

    return {
        user_id
        for blocker_id, blocked_id in relationships
        for user_id in (blocker_id, blocked_id)
        if user_id != user.pk
    }


def users_block_each_other(first_user, second_user):
    if not (
        getattr(first_user, "is_authenticated", False)
        and getattr(second_user, "is_authenticated", False)
    ):
        return False

    return UserBlock.objects.filter(
        Q(blocker=first_user, blocked=second_user)
        | Q(blocker=second_user, blocked=first_user)
    ).exists()
