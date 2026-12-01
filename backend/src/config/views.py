
import logging
import mimetypes

from django import forms
from django.contrib.auth import get_user_model, login, logout, update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm
from django.core.files.images import get_image_dimensions
from django.core.exceptions import ValidationError
from django.shortcuts import render, redirect, get_object_or_404
from django.http import Http404, FileResponse
from django.urls import reverse
from django.http import JsonResponse
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_GET, require_POST, require_http_methods
from django.db import IntegrityError, transaction
from django.db.models import Q, Prefetch
from django.utils import timezone
from pets.models import Pet, Post, Like, Comment, Follow, Notification, Report, UserBlock
from accounts.models import UserProfile
from pets.access import (
    blocked_user_ids as _blocked_user_ids,
    users_block_each_other as _users_block_each_other,
    visible_posts_for as _visible_posts_for,
)


User = get_user_model()
logger = logging.getLogger(__name__)


# --------------------------------------------------
# KULLANICI KAYIT FORMU
# --------------------------------------------------

class RegisterForm(forms.ModelForm):
    password1 = forms.CharField(
        label=_("Password"),
        min_length=8,
        widget=forms.PasswordInput,
    )

    password2 = forms.CharField(
        label=_("Confirm password"),
        widget=forms.PasswordInput,
    )

    class Meta:
        model = User
        fields = ("username", "email")
        labels = {
            "username": _("Username"),
            "email": _("Email"),
        }

    def clean_password1(self):
        password = self.cleaned_data.get("password1")
        if password:
            candidate = User(
                username=self.cleaned_data.get("username", ""),
                email=self.cleaned_data.get("email", ""),
            )
            validate_password(password, user=candidate)
        return password

    def clean(self):
        cleaned = super().clean()

        password1 = cleaned.get("password1")
        password2 = cleaned.get("password2")

        if password1 and password2 and password1 != password2:
            self.add_error(
                "password2",
                _("The passwords do not match."),
            )

        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password1"])

        if commit:
            user.save()

        return user


# --------------------------------------------------
# EVCİL HAYVAN FORMU
# --------------------------------------------------

class PetForm(forms.ModelForm):
    class Meta:
        model = Pet
        fields = (
            "name",
            "species",
            "breed",
            "birth_date",
            "photo",
            "photo_url",
            "bio",
            "city",
            "is_public",
            "notes",
        )

        labels = {
            "name": _("Pet name"),
            "species": _("Species"),
            "breed": _("Breed"),
            "birth_date": _("Birth date"),
            "photo": _("Upload a pet photo"),
            "photo_url": _("External photo URL (optional)"),
            "bio": _("Public bio"),
            "city": _("City"),
            "is_public": _("Show this profile in Discover"),
            "notes": _("Private notes"),
        }

        help_texts = {
            "is_public": _("Only basic profile details are shown publicly. Private notes and birth date stay private."),
            "notes": _("Only you can see these notes."),
            "bio": _("A short introduction, up to 280 characters."),
        }

        widgets = {
            "photo": forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}),
            "birth_date": forms.DateInput(attrs={"type": "date"}),
            "bio": forms.TextInput(attrs={
                "maxlength": 280,
                "placeholder": _("A little about your pet..."),
            }),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")
        if not photo:
            return photo

        if photo.size > 8 * 1024 * 1024:
            raise ValidationError(_("Pet photos must be 8 MB or smaller."))

        try:
            dimensions = get_image_dimensions(photo)
            photo.seek(0)
        except Exception:
            dimensions = None

        if not dimensions or not all(dimensions):
            raise ValidationError(_("Please upload a valid JPG, PNG or WEBP image."))
        if dimensions[0] * dimensions[1] > 25_000_000:
            raise ValidationError(_("Pet photos must be 25 megapixels or smaller."))

        return photo


# --------------------------------------------------
# FOTOĞRAF VE VİDEO PAYLAŞIM FORMU
# TEK DOSYA SEÇME ALANI
# --------------------------------------------------

class PostForm(forms.ModelForm):

    media_file = forms.FileField(
        label=_("Photo or video"),
        required=False,
        widget=forms.ClearableFileInput(
            attrs={
                "accept": (
                    "image/*,video/mp4,video/webm,"
                    ".jpg,.jpeg,.png,.gif,.webp,.mp4,.webm"
                ),
            }
        ),
    )

    class Meta:
        model = Post
        fields = ["pet", "caption", "visibility"]

        labels = {
            "pet": _("Which pet is this about?"),
            "caption": _("Caption"),
        }

        widgets = {
            "pet": forms.Select(),
            "caption": forms.Textarea(
                attrs={
                    "rows": 3,
                    "placeholder": (
                        _("Write a little about your pet...")
                    ),
                }
            ),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["pet"].required = False
        self.fields["pet"].empty_label = _("No specific pet")
        self.fields["visibility"].required = False
        self.fields["visibility"].initial = (
            self.instance.visibility or Post.VISIBILITY_PUBLIC
        )
        if user is not None and getattr(user, "is_authenticated", False):
            self.fields["pet"].queryset = Pet.objects.filter(owner=user)
        else:
            self.fields["pet"].queryset = Pet.objects.none()

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("visibility"):
            cleaned["visibility"] = (
                self.instance.visibility if self.instance.pk
                else Post.VISIBILITY_PUBLIC
            )
        return cleaned

    def clean_media_file(self):
        media = self.cleaned_data.get("media_file")

        # Yeni gönderide dosya zorunlu.
        # Düzenlemede mevcut dosya korunabilir.
        if not media:
            if not self.instance.pk:
                raise ValidationError(
                    _("Please choose a photo or video.")
                )

            if not self.instance.image and not self.instance.video:
                raise ValidationError(
                    _("Please choose a photo or video.")
                )

            return media

        # Maksimum dosya boyutu: 50 MB
        if media.size > 50 * 1024 * 1024:
            raise ValidationError(
                _("File size must be 50 MB or smaller.")
            )

        extension = media.name.lower().rsplit(".", 1)[-1]

        # Video kontrolü
        if extension in ("mp4", "webm"):
            return media

        # Fotoğraf kontrolü
        if extension in ("jpg", "jpeg", "png", "gif", "webp"):
            try:
                dimensions = get_image_dimensions(media)
                media.seek(0)
            except Exception:
                dimensions = None

            if dimensions and all(dimensions):
                if dimensions[0] * dimensions[1] > 25_000_000:
                    raise ValidationError(_("Photos must be 25 megapixels or smaller."))
                return media

        raise ValidationError(
            _("Unsupported or invalid file. Please use JPG, PNG, GIF, WEBP, MP4 or WEBM.")
        )

    def save(self, commit=True):
        post = super().save(commit=False)

        media = self.cleaned_data.get("media_file")

        if media:
            extension = media.name.lower().rsplit(".", 1)[-1]

            if extension in ("mp4", "webm"):
                post.image = None
                post.video = media

            else:
                post.video = None
                post.image = media

        if commit:
            post.save()
            self.save_m2m()

        return post


# --------------------------------------------------
# YORUM FORMU
# --------------------------------------------------

class CommentForm(forms.ModelForm):
    class Meta:
        model = Comment
        fields = ["text"]

        widgets = {
            "text": forms.Textarea(
                attrs={
                    "rows": 2,
                    "placeholder": _("Write a comment..."),
                }
            ),
        }




class ReportForm(forms.ModelForm):
    class Meta:
        model = Report
        fields = ("reason", "description")
        labels = {
            "reason": _("Why are you reporting this?"),
            "description": _("Additional details (optional)"),
        }
        widgets = {
            "reason": forms.RadioSelect(),
            "description": forms.Textarea(
                attrs={
                    "rows": 4,
                    "maxlength": 1000,
                    "placeholder": _("Share any details that may help our review team."),
                }
            ),
        }


class ProfileForm(forms.ModelForm):
    clear_avatar = forms.BooleanField(
        required=False,
        label=_("Remove current profile photo"),
    )

    class Meta:
        model = UserProfile
        fields = ("avatar", "bio")
        labels = {
            "avatar": _("Profile photo"),
            "bio": _("About me"),
        }
        widgets = {
            "avatar": forms.FileInput(attrs={
                "accept": "image/jpeg,image/png,image/webp",
            }),
            "bio": forms.Textarea(attrs={
                "rows": 4,
                "maxlength": 300,
                "placeholder": _("Tell us about yourself and your pets..."),
            }),
        }

    def save(self, commit=True):
        profile = super().save(commit=False)
        has_new_avatar = bool(self.files.get(self.add_prefix("avatar")))
        if self.cleaned_data.get("clear_avatar") and not has_new_avatar:
            profile.avatar = None
        if commit:
            profile.save()
        return profile

    def clean_avatar(self):
        avatar = self.cleaned_data.get("avatar")
        if not avatar:
            return avatar
        if avatar.size > 5 * 1024 * 1024:
            raise ValidationError(_("Profile photos must be 5 MB or smaller."))
        try:
            dimensions = get_image_dimensions(avatar)
            avatar.seek(0)
        except Exception:
            dimensions = None
        if not dimensions or not all(dimensions):
            raise ValidationError(_("Please upload a valid JPG, PNG or WEBP image."))
        if dimensions[0] * dimensions[1] > 25_000_000:
            raise ValidationError(_("Profile photos must be 25 megapixels or smaller."))
        return avatar

class AccountDetailsForm(forms.Form):
    username = forms.CharField(
        label=_("Username"),
        max_length=150,
        validators=User._meta.get_field("username").validators,
        widget=forms.TextInput(attrs={"autocomplete": "username"}),
    )
    email = forms.EmailField(
        label=_("Account email"),
        required=False,
        widget=forms.EmailInput(attrs={"autocomplete": "email"}),
    )
    current_password = forms.CharField(
        label=_("Current password"),
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )

    def __init__(self, *args, user, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_username(self):
        username = (self.cleaned_data.get("username") or "").strip()
        if User.objects.filter(username__iexact=username).exclude(pk=self.user.pk).exists():
            raise ValidationError(_("This username is already in use."))
        return username

    def clean_current_password(self):
        password = self.cleaned_data.get("current_password")
        if not self.user.check_password(password):
            raise ValidationError(_("Your current password is incorrect."))
        return password

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip()
        if email and User.objects.filter(email__iexact=email).exclude(pk=self.user.pk).exists():
            raise ValidationError(_("This email address is already in use."))
        return email


class DeleteAccountForm(forms.Form):
    current_password = forms.CharField(
        label=_("Current password"),
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )
    username_confirmation = forms.CharField(
        label=_("Type your username to confirm"),
        widget=forms.TextInput(attrs={"autocomplete": "off", "spellcheck": "false"}),
    )

    def __init__(self, *args, user, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_current_password(self):
        password = self.cleaned_data.get("current_password")
        if not self.user.check_password(password):
            raise ValidationError(_("Your current password is incorrect."))
        return password

    def clean_username_confirmation(self):
        value = (self.cleaned_data.get("username_confirmation") or "").strip()
        if value != self.user.username:
            raise ValidationError(_("The username does not match your account."))
        return value


# --------------------------------------------------
# ANA SAYFA
# --------------------------------------------------

def home(request):
    pets = []
    posts = []
    liked_post_ids = set()
    suggested_pets = []
    post_form = None

    if request.user.is_authenticated:
        pets = Pet.objects.filter(owner=request.user).order_by("-created_at")
        post_form = PostForm(user=request.user)

        if request.method == "POST" and "add_post" in request.POST:
            post_form = PostForm(request.POST, request.FILES, user=request.user)
            if post_form.is_valid():
                post = post_form.save(commit=False)
                post.author = request.user
                post.save()
                messages.success(request, _("Your post has been shared."))
                return redirect("home")

        hidden_user_ids = _blocked_user_ids(request.user)
        posts = (
            _visible_posts_for(request.user, Post.objects.all())
            .select_related("author", "author__profile", "pet")
            .prefetch_related(
                Prefetch(
                    "likes",
                    queryset=Like.objects.exclude(user_id__in=hidden_user_ids),
                ),
                Prefetch(
                    "comments",
                    queryset=Comment.objects.exclude(
                        author_id__in=hidden_user_ids
                    ).select_related("author"),
                ),
            )
            .order_by("-created_at")[:50]
        )
        liked_post_ids = set(
            Like.objects.filter(user=request.user, post__in=posts)
            .values_list("post_id", flat=True)
        )
        suggested_pets = (
            Pet.objects.filter(is_public=True)
            .exclude(owner=request.user)
            .exclude(owner_id__in=hidden_user_ids)
            .select_related("owner")
            .order_by("-created_at")[:5]
        )

    return render(
        request,
        "home.html",
        {
            "pets": pets,
            "posts": posts,
            "liked_post_ids": liked_post_ids,
            "post_form": post_form,
            "suggested_pets": suggested_pets,
        },
    )

# --------------------------------------------------
# KAYIT
# --------------------------------------------------

def register_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    form = RegisterForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        return redirect("dashboard")

    return render(
        request,
        "register.html",
        {"form": form},
    )


# --------------------------------------------------
# GİRİŞ
# --------------------------------------------------

def login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    form = AuthenticationForm(
        request,
        data=request.POST or None,
    )

    if request.method == "POST" and form.is_valid():
        login(request, form.get_user())
        return redirect("dashboard")

    return render(
        request,
        "login.html",
        {"form": form},
    )






# --------------------------------------------------
# KULLANICI PANELİ
# --------------------------------------------------

@login_required
def dashboard(request):

    form = PetForm()
    post_form = PostForm(user=request.user)

    if request.method == "POST":

        # Yeni gönderi
        if "add_post" in request.POST:
            post_form = PostForm(
                request.POST,
                request.FILES,
                user=request.user,
            )

            if post_form.is_valid():
                post = post_form.save(commit=False)
                post.author = request.user
                post.save()

                return redirect("dashboard")

        # Yeni evcil hayvan
        else:
            form = PetForm(request.POST, request.FILES)

            if form.is_valid():
                pet = form.save(commit=False)
                pet.owner = request.user
                pet.save()

                return redirect("dashboard")

    pets = Pet.objects.filter(
        owner=request.user
    )

    posts = (
        _visible_posts_for(request.user, Post.objects.all())
        .select_related("author", "author__profile", "pet")
        .prefetch_related(
            Prefetch(
                "likes",
                queryset=Like.objects.exclude(user_id__in=_blocked_user_ids(request.user)),
            ),
            Prefetch(
                "comments",
                queryset=Comment.objects.exclude(
                    author_id__in=_blocked_user_ids(request.user)
                ).select_related("author"),
            ),
        )
        .order_by("-created_at")
    )

    liked_post_ids = set(
        Like.objects
        .filter(user=request.user)
        .values_list("post_id", flat=True)
    )

    return render(
        request,
        "dashboard.html",
        {
            "pets": pets,
            "form": form,
            "post_form": post_form,
            "posts": posts,
            "liked_post_ids": liked_post_ids,
        },
    )


# --------------------------------------------------
# PET DÜZENLEME VE SİLME
# --------------------------------------------------

@login_required
def edit_pet(request, pk):
    pet = get_object_or_404(Pet, pk=pk, owner=request.user)

    if request.method == "POST":
        form = PetForm(request.POST, request.FILES, instance=pet)
        if form.is_valid():
            form.save()
            messages.success(request, _("Pet profile updated successfully."))
            return redirect("dashboard")
    else:
        form = PetForm(instance=pet)

    return render(
        request,
        "edit_pet.html",
        {"form": form, "pet": pet},
    )


@login_required
@require_POST
def delete_pet(request, pk):
    pet = get_object_or_404(Pet, pk=pk, owner=request.user)
    pet_name = pet.name
    pet.delete()
    messages.success(
        request,
        _("%(pet_name)s's profile was deleted.") % {"pet_name": pet_name},
    )
    return redirect("dashboard")


# --------------------------------------------------
# ÇIKIŞ
# --------------------------------------------------

@login_required
@require_POST
def logout_view(request):
    logout(request)
    return redirect("home")


# --------------------------------------------------
# BEĞENİ
# --------------------------------------------------

@login_required
@require_POST
def toggle_like(request, pk):
    post = get_object_or_404(_visible_posts_for(request.user), pk=pk)
    if _users_block_each_other(request.user, post.author):
        raise Http404

    like = Like.objects.filter(
        post=post,
        user=request.user,
    ).first()

    if like:
        like.delete()
    else:
        with transaction.atomic():
            Like.objects.create(post=post, user=request.user)
            if post.author_id != request.user.pk:
                Notification.objects.create(
                    recipient=post.author,
                    actor=request.user,
                    notification_type=Notification.TYPE_LIKE,
                    post=post,
                )

    next_url = request.POST.get("next", "")

    if url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(next_url)

    return redirect(f"/panelim/#post-{post.pk}")
# --------------------------------------------------
# YORUM EKLEME
# --------------------------------------------------

@login_required
@require_POST
def add_comment(request, pk):
    post = get_object_or_404(_visible_posts_for(request.user), pk=pk)
    if _users_block_each_other(request.user, post.author):
        raise Http404
    comment_form = CommentForm(request.POST)
    saved_comment = None

    if comment_form.is_valid():
        saved_comment = comment_form.save(commit=False)
        saved_comment.post = post
        saved_comment.author = request.user
        with transaction.atomic():
            saved_comment.save()
            if post.author_id != request.user.pk:
                Notification.objects.create(
                    recipient=post.author,
                    actor=request.user,
                    notification_type=Notification.TYPE_COMMENT,
                    post=post,
                    comment=saved_comment,
                )

    next_url = request.POST.get("next", "")

    if url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(next_url)

    detail_url = reverse("post_detail", kwargs={"pk": post.pk})
    if saved_comment is not None:
        detail_url += f"#comment-{saved_comment.pk}"
    return redirect(detail_url)
# --------------------------------------------------
# YORUM DÜZENLEME
# --------------------------------------------------

@login_required
def edit_comment(request, comment_pk):
    comment = get_object_or_404(
        Comment,
        pk=comment_pk,
        author=request.user,
    )
    if _users_block_each_other(request.user, comment.post.author):
        raise Http404

    return_to_reels = (
        request.POST.get("next") == "reels"
        if request.method == "POST"
        else request.GET.get("next") == "reels"
    )

    if request.method == "POST":
        form = CommentForm(request.POST, instance=comment)

        if form.is_valid():
            form.save()

            if return_to_reels:
                return redirect(f"/reels/#reel-{comment.post_id}")

            return redirect(f"/panelim/#post-{comment.post_id}")
    else:
        form = CommentForm(instance=comment)

    return render(
        request,
        "edit_comment.html",
        {
            "form": form,
            "comment": comment,
            "return_to_reels": return_to_reels,
        },
    )


@login_required
@require_POST
def delete_comment(request, comment_pk):
    comment = get_object_or_404(
        Comment,
        pk=comment_pk,
        author=request.user,
    )
    if _users_block_each_other(request.user, comment.post.author):
        raise Http404

    post_id = comment.post_id
    return_to_reels = request.POST.get("next") == "reels"

    comment.delete()

    if return_to_reels:
        return redirect(f"/reels/#reel-{post_id}")

    return redirect(f"/panelim/#post-{post_id}")


# --------------------------------------------------
# GÖNDERİ DÜZENLEME
# --------------------------------------------------

@login_required
def edit_post(request, pk):
    post = get_object_or_404(
        Post,
        pk=pk,
        author=request.user,
    )

    if request.method == "POST":
        post_form = PostForm(
            request.POST,
            request.FILES,
            instance=post,
            user=request.user,
        )

        if post_form.is_valid():
            post_form.save()
            return redirect("dashboard")

    else:
        post_form = PostForm(instance=post, user=request.user)

    return render(
        request,
        "edit_post.html",
        {
            "post_form": post_form,
            "post": post,
        },
    )


# --------------------------------------------------
# GÖNDERİ SİLME
# --------------------------------------------------

@login_required
@require_POST
def delete_post(request, pk):
    post = get_object_or_404(
        Post,
        pk=pk,
        author=request.user,
    )

    post.delete()

    return redirect("dashboard")
@login_required
def reels_view(request):
    reels = (
        _visible_posts_for(
            request.user,
            Post.objects.filter(video__isnull=False).exclude(video=""),
        )
        .select_related("author", "pet")
        .prefetch_related(
            Prefetch(
                "likes",
                queryset=Like.objects.exclude(user_id__in=_blocked_user_ids(request.user)),
            ),
            Prefetch(
                "comments",
                queryset=Comment.objects.exclude(
                    author_id__in=_blocked_user_ids(request.user)
                ).select_related("author"),
            ),
        )
        .order_by("-created_at")
    )

    liked_post_ids = set(
        Like.objects
        .filter(user=request.user, post__in=reels)
        .values_list("post_id", flat=True)
    )

    return render(
        request,
        "reels.html",
        {
            "reels": reels,
            "liked_post_ids": liked_post_ids,
        },
    )


# --------------------------------------------------
# KULLANICI PROFİLİ
# --------------------------------------------------

def post_media(request, pk, kind):
    """Stream a post's media only after checking the viewer's visibility rights."""
    post = get_object_or_404(_visible_posts_for(request.user), pk=pk)
    if kind == "image":
        media = post.image
    elif kind == "video":
        media = post.video
    else:
        raise Http404

    if not media:
        raise Http404

    try:
        file_handle = media.open("rb")
    except (FileNotFoundError, OSError):
        raise Http404

    content_type = mimetypes.guess_type(media.name)[0] or "application/octet-stream"
    response = FileResponse(file_handle, content_type=content_type)
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"
    return response


def post_detail(request, pk):
    post = get_object_or_404(
        _visible_posts_for(request.user)
        .select_related("author", "author__profile", "pet")
        .prefetch_related("comments__author__profile", "likes"),
        pk=pk,
    )

    if request.user.is_authenticated and _users_block_each_other(request.user, post.author):
        raise Http404

    comments = post.comments.exclude(
        author_id__in=_blocked_user_ids(request.user)
    ).select_related("author", "author__profile")
    liked = (
        request.user.is_authenticated
        and Like.objects.filter(post=post, user=request.user).exists()
    )

    return render(
        request,
        "post_detail.html",
        {
            "post": post,
            "comments": comments,
            "liked": liked,
        },
    )


def user_profile(request, username):
    profile_user = get_object_or_404(
        User,
        username=username,
    )

    if request.user.is_authenticated and _users_block_each_other(request.user, profile_user):
        raise Http404

    profile, _ = UserProfile.objects.get_or_create(
        user=profile_user,
    )

    posts = (
        _visible_posts_for(request.user, Post.objects.filter(author=profile_user))
        .select_related("author", "pet")
        .order_by("-created_at")
    )

    # Private pet profiles are visible only to their owner.
    pets = Pet.objects.filter(owner=profile_user)
    if not (request.user.is_authenticated and request.user.pk == profile_user.pk):
        pets = pets.filter(is_public=True)

    follower_count = Follow.objects.filter(
        following=profile_user
    ).count()

    following_count = Follow.objects.filter(
        follower=profile_user
    ).count()

    is_following = False

    if request.user.is_authenticated:
        is_following = Follow.objects.filter(
            follower=request.user,
            following=profile_user,
        ).exists()

    return render(
        request,
        "user_profile.html",
        {
            "profile_user": profile_user,
            "profile": profile,
            "posts": posts,
            "pets": pets,
            "follower_count": follower_count,
            "following_count": following_count,
            "is_following": is_following,
            "is_blocking": (
                request.user.is_authenticated
                and UserBlock.objects.filter(blocker=request.user, blocked=profile_user).exists()
            ),
            "blocked_users": (
                UserBlock.objects.filter(blocker=request.user).select_related("blocked")
                if request.user.is_authenticated and request.user.pk == profile_user.pk
                else []
            ),
        },
    )


def pet_detail(request, pk):
    pet = get_object_or_404(
        Pet.objects.select_related("owner"),
        pk=pk,
    )

    # Public pets can be viewed by anyone. Private pets are visible only
    # to their owner, and never across a blocked relationship.
    if not pet.is_public and not (
        request.user.is_authenticated and request.user.pk == pet.owner_id
    ):
        raise Http404

    if request.user.is_authenticated and _users_block_each_other(
        request.user,
        pet.owner,
    ):
        raise Http404

    posts = (
        _visible_posts_for(request.user, Post.objects.filter(pet=pet))
        .select_related("author", "author__profile", "pet")
        .order_by("-created_at")
    )

    return render(
        request,
        "pet_detail.html",
        {
            "pet": pet,
            "posts": posts,
            "is_owner": (
                request.user.is_authenticated
                and request.user.pk == pet.owner_id
            ),
        },
    )


# --------------------------------------------------
# PROFİL DÜZENLEME
# --------------------------------------------------

@login_required
def edit_profile(request):
    profile, _ = UserProfile.objects.get_or_create(
        user=request.user,
    )

    if request.method == "POST":
        form = ProfileForm(
            request.POST,
            request.FILES,
            instance=profile,
        )

        if form.is_valid():
            form.save()
            return redirect(
                "user_profile",
                username=request.user.username,
            )
    else:
        form = ProfileForm(instance=profile)

    return render(
        request,
        "edit_profile.html",
        {
            "form": form,
            "profile": profile,
        },
    )


@login_required
def account_settings(request):
    profile, profile_created = UserProfile.objects.get_or_create(user=request.user)

    email_form = AccountDetailsForm(
        user=request.user,
        initial={"username": request.user.username, "email": request.user.email},
    )
    profile_form = ProfileForm(instance=profile)
    password_form = PasswordChangeForm(request.user)
    delete_form = DeleteAccountForm(user=request.user)

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "update_email":
            email_form = AccountDetailsForm(request.POST, user=request.user)
            if email_form.is_valid():
                request.user.username = email_form.cleaned_data["username"]
                request.user.email = email_form.cleaned_data["email"]
                request.user.save(update_fields=["username", "email"])
                messages.success(request, _("Your account email has been updated."))
                return redirect("settings")

        elif action == "update_profile":
            profile_form = ProfileForm(
                request.POST,
                request.FILES,
                instance=profile,
            )
            if profile_form.is_valid():
                previous_avatar = profile.avatar
                updated_profile = profile_form.save()
                if (
                    previous_avatar
                    and (
                        not updated_profile.avatar
                        or previous_avatar.name != updated_profile.avatar.name
                    )
                ):
                    old_storage = previous_avatar.storage
                    old_name = previous_avatar.name
                    transaction.on_commit(
                        lambda storage=old_storage, name=old_name: storage.delete(name)
                    )
                messages.success(request, _("Your profile has been updated."))
                return redirect("settings")

        elif action == "change_password":
            password_form = PasswordChangeForm(request.user, request.POST)
            if password_form.is_valid():
                user = password_form.save()
                update_session_auth_hash(request, user)
                messages.success(request, _("Your password has been changed."))
                return redirect("settings")

        elif action == "update_pet_visibility":
            try:
                pet_id = int(request.POST.get("pet_id", ""))
            except (TypeError, ValueError):
                raise Http404
            pet = get_object_or_404(Pet, pk=pet_id, owner=request.user)
            visibility = request.POST.get("visibility")
            if visibility not in {"public", "private"}:
                raise Http404
            pet.is_public = visibility == "public"
            pet.save(update_fields=["is_public"])
            messages.success(
                request,
                _("The visibility of %(pet)s has been updated.")
                % {"pet": pet.name},
            )
            return redirect("settings")

        elif action == "delete_account":
            delete_form = DeleteAccountForm(request.POST, user=request.user)
            if delete_form.is_valid():
                user = request.user
                media_to_delete = []

                user_profile = UserProfile.objects.filter(user=user).first()
                if user_profile and user_profile.avatar:
                    media_to_delete.append(
                        (user_profile.avatar.storage, user_profile.avatar.name)
                    )

                for pet in Pet.objects.filter(owner=user):
                    if pet.photo:
                        media_to_delete.append((pet.photo.storage, pet.photo.name))

                for post in Post.objects.filter(author=user):
                    for media_field in (post.image, post.video):
                        if media_field:
                            media_to_delete.append((media_field.storage, media_field.name))

                def cleanup_uploaded_media():
                    for storage, name in media_to_delete:
                        try:
                            storage.delete(name)
                        except Exception:
                            logger.exception("Could not delete account media file %s", name)

                with transaction.atomic():
                    user.delete()
                    transaction.on_commit(cleanup_uploaded_media)

                logout(request)
                return render(request, "account_deleted.html")

    # Never allow browser-restored focus to jump a fresh settings visit
    # into the password section.
    for current_form in (email_form, profile_form, password_form, delete_form):
        for field in current_form.fields.values():
            field.widget.attrs.pop("autofocus", None)

    blocked_users = (
        UserBlock.objects.filter(blocker=request.user)
        .select_related("blocked")
        .order_by("blocked__username")
    )
    pets = Pet.objects.filter(owner=request.user).order_by("name")

    return render(
        request,
        "account_settings.html",
        {
            "email_form": email_form,
            "profile_form": profile_form,
            "password_form": password_form,
            "delete_form": delete_form,
            "pets": pets,
            "blocked_users": blocked_users,
        },
    )


# --------------------------------------------------
# TAKİP ET / TAKİBİ BIRAK
# --------------------------------------------------

@login_required
@require_POST
def toggle_follow(request, username):
    target_user = get_object_or_404(
        User,
        username=username,
    )

    # A blocked relationship cannot be followed in either direction.
    if target_user == request.user:
        return redirect("user_profile", username=request.user.username)
    if _users_block_each_other(request.user, target_user):
        Follow.objects.filter(
            Q(follower=request.user, following=target_user)
            | Q(follower=target_user, following=request.user)
        ).delete()
        messages.info(request, _("This account is unavailable because of a block."))
        return redirect("user_profile", username=request.user.username)

    follow = Follow.objects.filter(
        follower=request.user,
        following=target_user,
    )

    if follow.exists():
        follow.delete()
    else:
        with transaction.atomic():
            follow, created = Follow.objects.get_or_create(
                follower=request.user,
                following=target_user,
            )
            if created:
                Notification.objects.create(
                    recipient=target_user,
                    actor=request.user,
                    notification_type=Notification.TYPE_FOLLOW,
                )

    return redirect(
        "user_profile",
        username=target_user.username,
    )




@login_required
@require_POST
def toggle_block(request, username):
    target_user = get_object_or_404(User, username=username)
    next_url = request.POST.get("next", "")
    safe_next = (
        next_url
        if next_url and url_has_allowed_host_and_scheme(
            next_url,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure(),
        )
        else None
    )

    def return_destination():
        if safe_next:
            return redirect(safe_next)
        return redirect("user_profile", username=request.user.username)

    if target_user.pk == request.user.pk:
        messages.error(request, _("You cannot block your own account."))
        return return_destination()

    block = UserBlock.objects.filter(blocker=request.user, blocked=target_user)
    if block.exists():
        block.delete()
        messages.success(
            request,
            _("You have unblocked @%(username)s.") % {"username": target_user.username},
        )
        # If the other person also blocked this user, their profile remains hidden.
        return return_destination()

    with transaction.atomic():
        UserBlock.objects.get_or_create(blocker=request.user, blocked=target_user)
        Follow.objects.filter(
            Q(follower=request.user, following=target_user)
            | Q(follower=target_user, following=request.user)
        ).delete()
        Notification.objects.filter(
            Q(actor=request.user, recipient=target_user)
            | Q(actor=target_user, recipient=request.user)
        ).delete()
    messages.success(
        request,
        _("You have blocked @%(username)s.") % {"username": target_user.username},
    )

    return return_destination()


# --------------------------------------------------
# BİLDİRİMLER
# --------------------------------------------------

@login_required
@require_GET
def unread_notification_count(request):
    unread_count = Notification.objects.filter(
        recipient=request.user,
        read_at__isnull=True,
    ).exclude(
        actor_id__in=_blocked_user_ids(request.user)
    ).exclude(
        notification_type=Notification.TYPE_MESSAGE
    ).count()
    return JsonResponse({"unread_count": unread_count})


@login_required
def notifications_view(request):
    notifications = (
        Notification.objects
        .filter(recipient=request.user)
        .exclude(actor_id__in=_blocked_user_ids(request.user))
        .exclude(notification_type=Notification.TYPE_MESSAGE)
        .select_related("actor", "actor__profile", "post", "comment")
        .order_by("-created_at")[:100]
    )

    return render(
        request,
        "notifications.html",
        {"notifications": notifications},
    )


@login_required
def open_notification(request, pk):
    notification = get_object_or_404(
        Notification.objects.select_related("actor", "post", "comment"),
        pk=pk,
        recipient=request.user,
    )

    if _users_block_each_other(request.user, notification.actor):
        return redirect("notifications")

    if notification.read_at is None:
        Notification.objects.filter(
            pk=notification.pk,
            recipient=request.user,
            read_at__isnull=True,
        ).update(read_at=timezone.now())

    if notification.notification_type == Notification.TYPE_MESSAGE:
        from chat.models import Conversation
        conversation = Conversation.objects.filter(
            Q(user_one=request.user, user_two=notification.actor)
            | Q(user_two=request.user, user_one=notification.actor)
        ).first()
        if conversation:
            return redirect("chat:chat_conversation", conversation_id=conversation.pk)
        return redirect("chat:chat_inbox")

    if notification.notification_type == Notification.TYPE_FOLLOW:
        return redirect(
            "user_profile",
            username=notification.actor.username,
        )

    if notification.post_id:
        detail_url = reverse(
            "post_detail",
            kwargs={"pk": notification.post_id},
        )
        if (
            notification.notification_type == Notification.TYPE_COMMENT
            and notification.comment_id
        ):
            detail_url += f"#comment-{notification.comment_id}"
        return redirect(detail_url)

    return redirect("notifications")


@login_required
@require_POST
def mark_all_notifications_read(request):
    Notification.objects.filter(
        recipient=request.user,
        read_at__isnull=True,
    ).update(read_at=timezone.now())
    return redirect("notifications")




# --------------------------------------------------
# GÜVENLİK VE ŞİKÂYET SİSTEMİ
# --------------------------------------------------

def _report_destination(target_user=None, target_post=None):
    if target_user is not None:
        return reverse("user_profile", kwargs={"username": target_user.username})
    return reverse("post_detail", kwargs={"pk": target_post.pk})


def _report_target(request, *, target_user=None, target_post=None):
    if target_user is not None and target_user.pk == request.user.pk:
        messages.error(request, _("You cannot report your own account."))
        return redirect(_report_destination(target_user=target_user))

    if target_post is not None and target_post.author_id == request.user.pk:
        messages.error(request, _("You cannot report your own post."))
        return redirect(_report_destination(target_post=target_post))

    destination = _report_destination(
        target_user=target_user,
        target_post=target_post,
    )
    target_label = (
        f"@{target_user.username}"
        if target_user is not None
        else _("Post #%(post_id)s") % {"post_id": target_post.pk}
    )

    if request.method == "POST":
        form = ReportForm(request.POST)
        if form.is_valid():
            active_reports = Report.objects.filter(
                reporter=request.user,
                status__in=(Report.STATUS_PENDING, Report.STATUS_REVIEWING),
            )
            if target_user is not None:
                active_reports = active_reports.filter(target_user=target_user)
            else:
                active_reports = active_reports.filter(target_post=target_post)

            if active_reports.exists():
                messages.info(request, _("You already have an active report for this item."))
                return redirect(destination)

            report = form.save(commit=False)
            report.reporter = request.user
            report.target_user = target_user
            report.target_post = target_post

            try:
                with transaction.atomic():
                    report.save()
            except IntegrityError:
                # A concurrent duplicate is stopped by the database constraint.
                messages.info(request, _("You already have an active report for this item."))
            else:
                messages.success(
                    request,
                    _("Thank you. Your report has been sent to our moderation team."),
                )
            return redirect(destination)
    else:
        form = ReportForm()

    return render(
        request,
        "report_form.html",
        {
            "form": form,
            "target_label": target_label,
            "cancel_url": destination,
        },
    )


@login_required
@require_http_methods(["GET", "POST"])
def report_user(request, username):
    target_user = get_object_or_404(User, username=username)
    return _report_target(request, target_user=target_user)


@login_required
@require_http_methods(["GET", "POST"])
def report_post(request, pk):
    target_post = get_object_or_404(
        _visible_posts_for(request.user).select_related("author"),
        pk=pk,
    )
    return _report_target(request, target_post=target_post)


# --------------------------------------------------
# TAKİPÇİLER
# --------------------------------------------------

def user_followers(request, username):
    profile_user = get_object_or_404(
        User,
        username=username,
    )

    if request.user.is_authenticated and _users_block_each_other(request.user, profile_user):
        raise Http404

    relationships = (
        Follow.objects
        .filter(following=profile_user)
        .exclude(follower_id__in=_blocked_user_ids(request.user))
        .select_related("follower")
    )

    people = [relationship.follower for relationship in relationships]

    return render(
        request,
        "user_connections.html",
        {
            "profile_user": profile_user,
            "people": people,
            "page_title": _("Followers"),
        },
    )


# --------------------------------------------------
# TAKİP EDİLENLER
# --------------------------------------------------

def user_following(request, username):
    profile_user = get_object_or_404(
        User,
        username=username,
    )

    if request.user.is_authenticated and _users_block_each_other(request.user, profile_user):
        raise Http404

    relationships = (
        Follow.objects
        .filter(follower=profile_user)
        .exclude(following_id__in=_blocked_user_ids(request.user))
        .select_related("following")
    )

    people = [relationship.following for relationship in relationships]

    return render(
        request,
        "user_connections.html",
        {
            "profile_user": profile_user,
            "people": people,
            "page_title": _("Following"),
        },
    )