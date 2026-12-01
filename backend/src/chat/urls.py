from django.urls import path
from . import views

app_name = "chat"
urlpatterns = [
    path("sayac/", views.unread_message_count, name="unread_message_count"),
    path("", views.inbox, name="chat_inbox"),
    path("yeni/<str:username>/", views.start_conversation, name="chat_start"),
    path("<int:conversation_id>/", views.conversation_detail, name="chat_conversation"),
    path("<int:conversation_id>/yeni-mesajlar/", views.new_messages, name="chat_new_messages"),
]
