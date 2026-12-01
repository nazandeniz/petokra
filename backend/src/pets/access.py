"""Shared visibility helpers for one-way user blocks.

A block is stored in one direction, but product visibility is mutual:
either participant stops seeing the other participant's social content.
"""
from django.db.models import Q

from .models import Follow, Post, UserBlock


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



def visible_posts_for(user, queryset=None):
    """Posts visible to a viewer, always respecting mutual blocks."""
    queryset = Post.objects.all() if queryset is None else queryset
    queryset = queryset.exclude(author_id__in=blocked_user_ids(user))
    if not getattr(user, "is_authenticated", False):
        return queryset.filter(visibility=Post.VISIBILITY_PUBLIC)
    following_ids = Follow.objects.filter(
        follower=user
    ).values_list("following_id", flat=True)
    return queryset.filter(
        Q(visibility=Post.VISIBILITY_PUBLIC)
        | Q(author=user)
        | Q(visibility=Post.VISIBILITY_FOLLOWERS, author_id__in=following_ids)
    )
