from django.contrib import messages as flash_messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import Q, Max, Count
from django.http import JsonResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from pets.access import blocked_user_ids, users_block_each_other
from pets.models import Notification
from .models import Conversation, Message

User = get_user_model()


def _conversation_for(user, other):
    if user.pk == other.pk or users_block_each_other(user, other):
        raise Http404
    first_id, second_id = sorted((user.pk, other.pk))
    conversation, _ = Conversation.objects.get_or_create(user_one_id=first_id, user_two_id=second_id)
    return conversation


def _visible_conversation(user, conversation_id):
    conversation = get_object_or_404(
        Conversation.objects.select_related("user_one", "user_two"),
        Q(user_one=user) | Q(user_two=user),
        pk=conversation_id,
    )
    other = conversation.other_user(user)
    if users_block_each_other(user, other):
        raise Http404
    return conversation, other


@login_required
@require_GET
def unread_message_count(request):
    unread_count = Message.objects.filter(
        conversation__in=Conversation.objects.filter(
            Q(user_one=request.user) | Q(user_two=request.user)
        ),
        read_at__isnull=True,
    ).exclude(sender=request.user).exclude(
        sender_id__in=blocked_user_ids(request.user)
    ).count()
    return JsonResponse({"unread_count": unread_count})


@login_required
def inbox(request):
    conversations = Conversation.objects.filter(
        Q(user_one=request.user) | Q(user_two=request.user)
    ).select_related("user_one", "user_two").annotate(
        last_message_at=Max("messages__created_at"),
        unread_count=Count("messages", filter=Q(messages__read_at__isnull=True) & ~Q(messages__sender=request.user)),
    ).order_by("-last_message_at", "-updated_at")
    conversation_rows = []
    for conversation in conversations:
        other_user = conversation.other_user(request.user)
        if users_block_each_other(request.user, other_user):
            continue
        conversation_rows.append({
            "conversation": conversation,
            "other_user": other_user,
            "last_message": conversation.messages.last(),
            "unread_count": conversation.unread_count,
        })
    return render(request, "chat/inbox.html", {"conversations": conversation_rows})


@login_required
@require_GET
def start_conversation(request, username):
    other = get_object_or_404(User, username=username, is_active=True)
    conversation = _conversation_for(request.user, other)
    return redirect("chat:chat_conversation", conversation_id=conversation.pk)


@login_required
def conversation_detail(request, conversation_id):
    conversation, other = _visible_conversation(request.user, conversation_id)
    if request.method == "POST":
        body = request.POST.get("body", "").strip()
        if not body:
            flash_messages.error(request, _("Please write a message."))
        elif len(body) > 2000:
            flash_messages.error(request, _("Messages can contain up to 2000 characters."))
        else:
            with transaction.atomic():
                Message.objects.create(conversation=conversation, sender=request.user, body=body)
                Notification.objects.create(
                    recipient=other,
                    actor=request.user,
                    notification_type=Notification.TYPE_MESSAGE,
                )
                Conversation.objects.filter(pk=conversation.pk).update(updated_at=timezone.now())
            return redirect("chat:chat_conversation", conversation_id=conversation.pk)
    Message.objects.filter(conversation=conversation, read_at__isnull=True).exclude(sender=request.user).update(read_at=timezone.now())
    chat_messages = list(conversation.messages.select_related("sender").all()[:300])
    return render(request, "chat/conversation.html", {
        "conversation": conversation, "other_user": other,
        "chat_messages": chat_messages,
        "last_message_id": chat_messages[-1].pk if chat_messages else 0,
    })


@login_required
@require_GET
def new_messages(request, conversation_id):
    conversation, _ = _visible_conversation(request.user, conversation_id)
    try:
        after_id = max(0, int(request.GET.get("after", "0")))
    except (TypeError, ValueError):
        after_id = 0
    incoming = list(conversation.messages.filter(pk__gt=after_id).exclude(sender=request.user).select_related("sender").order_by("created_at", "pk")[:100])
    if incoming:
        Message.objects.filter(pk__in=[m.pk for m in incoming], read_at__isnull=True).update(read_at=timezone.now())
    return JsonResponse({"messages": [{
        "id": m.pk, "sender": m.sender.username, "body": m.body,
        "created_at": timezone.localtime(m.created_at).strftime("%H:%M"),
    } for m in incoming]})
