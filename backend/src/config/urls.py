
from django.contrib import admin
from django.urls import include, path, re_path
from django.conf import settings
from django.conf.urls.static import static
from django.contrib.auth import views as auth_views
from django.shortcuts import render

from . import views
from .views import (
    home,
    register_view,
    login_view,
    dashboard,
    logout_view,
)


def discover(request):
    return render(request, "discover.html")


urlpatterns = [
    # Intercept legacy post-media paths so /media/ cannot bypass post privacy.
    re_path(
        r"^media/(?P<media_path>(?:posts|videos)/.+)$",
        views.legacy_post_media,
        name="legacy_post_media",
    ),
    path("gonderi/<int:pk>/medya/<str:field>/", views.post_media, name="post_media"),
    path("kesfet/", discover, name="discover"),
    # Ana sayfa
    path("", home, name="home"),

    # Kullanıcı kayıt ve giriş işlemleri
    path("register/", register_view, name="register"),
    path("login/", login_view, name="login"),
    path("cikis/", logout_view, name="logout"),

    # Kullanıcı paneli
    path("panelim/", dashboard, name="dashboard"),

    # Reels
    path("reels/", views.reels_view, name="reels"),

    # Evcil hayvan yönetimi
    path("pet/<int:pk>/duzenle/", views.edit_pet, name="edit_pet"),
    path("pet/<int:pk>/sil/", views.delete_pet, name="delete_pet"),

    # Public pet detail page
    path(
        "hayvan/<int:pk>/",
        views.pet_detail,
        name="pet_detail",
    ),

    # Kullanıcı profili
    path(
        "kullanici/<str:username>/",
        views.user_profile,
        name="user_profile",
    ),
    path(
        "profilim/duzenle/",
        views.edit_profile,
        name="edit_profile",
    ),
    path(
        "ayarlar/",
        views.account_settings,
        name="settings",
    ),

    # Bildirimler
    path("bildirimler/sayac/", views.unread_notification_count, name="notification_unread_count"),
    path("bildirimler/", views.notifications_view, name="notifications"),
    path(
        "bildirimler/okundu/",
        views.mark_all_notifications_read,
        name="mark_all_notifications_read",
    ),
    path(
        "bildirimler/<int:pk>/ac/",
        views.open_notification,
        name="open_notification",
    ),

    # Şikâyet sistemi
    path(
        "sikayet/kullanici/<str:username>/",
        views.report_user,
        name="report_user",
    ),
    path(
        "sikayet/gonderi/<int:pk>/",
        views.report_post,
        name="report_post",
    ),

    # Takip sistemi
    path(
        "kullanici/<str:username>/takip-et/",
        views.toggle_follow,
        name="toggle_follow",
    ),
    path(
        "kullanici/<str:username>/engelle/",
        views.toggle_block,
        name="toggle_block",
    ),
    path(
        "kullanici/<str:username>/takipciler/",
        views.user_followers,
        name="user_followers",
    ),
    path(
        "kullanici/<str:username>/takip-edilenler/",
        views.user_following,
        name="user_following",
    ),

    # Yorum işlemleri
    path(
        "yorum/<int:comment_pk>/duzenle/",
        views.edit_comment,
        name="edit_comment",
    ),
    path(
        "yorum/<int:comment_pk>/sil/",
        views.delete_comment,
        name="delete_comment",
    ),

    # Şifre sıfırlama
    path(
        "sifremi-unuttum/",
        auth_views.PasswordResetView.as_view(
            template_name="registration/password_reset_form.html",
            email_template_name="registration/password_reset_email.html",
            subject_template_name="registration/password_reset_subject.txt",
            success_url="/sifremi-unuttum/gonderildi/",
        ),
        name="password_reset",
    ),
    path(
        "sifremi-unuttum/gonderildi/",
        auth_views.PasswordResetDoneView.as_view(
            template_name="registration/password_reset_done.html",
        ),
        name="password_reset_done",
    ),
    path(
        "sifre-yenile/<uidb64>/<token>/",
        auth_views.PasswordResetConfirmView.as_view(
            template_name="registration/password_reset_confirm.html",
            success_url="/sifre-yenilendi/",
        ),
        name="password_reset_confirm",
    ),
    path(
        "sifre-yenilendi/",
        auth_views.PasswordResetCompleteView.as_view(
            template_name="registration/password_reset_complete.html",
        ),
        name="password_reset_complete",
    ),

    # Gönderi işlemleri
    path(
        "gonderi/<int:pk>/",
        views.post_detail,
        name="post_detail",
    ),
    path(
        "gonderi/<int:pk>/begeni/",
        views.toggle_like,
        name="toggle_like",
    ),
    path(
        "gonderi/<int:pk>/yorum/",
        views.add_comment,
        name="add_comment",
    ),
    path(
        "gonderi/<int:pk>/duzenle/",
        views.edit_post,
        name="edit_post",
    ),
    path(
        "gonderi/<int:pk>/sil/",
        views.delete_post,
        name="delete_post",
    ),

    # API adresleri
    path("api/accounts/", include("accounts.urls")),
    path("api/pets/", include("pets.urls")),

    # Özel mesajlaşma
    path("mesajlar/", include("chat.urls", namespace="chat")),

    # Dil değiştirme
    path("i18n/", include("django.conf.urls.i18n")),

    # Django admin
    path("admin/", admin.site.urls),
]


# Geliştirme ortamında medya dosyalarını sun
if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT,
    )
