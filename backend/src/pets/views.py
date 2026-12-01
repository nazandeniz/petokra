from django.utils.translation import gettext as _
from django.core.files.images import get_image_dimensions
from django.urls import reverse

from rest_framework import generics, serializers
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.authentication import SessionAuthentication
from rest_framework_simplejwt.authentication import JWTAuthentication

from .models import Pet, Post
from .access import blocked_user_ids, visible_posts_for


class PetSerializer(serializers.ModelSerializer):
    def validate_photo(self, photo):
        if not photo:
            return photo
        if photo.size > 8 * 1024 * 1024:
            raise serializers.ValidationError(_("Pet photos must be 8 MB or smaller."))
        try:
            dimensions = get_image_dimensions(photo)
            photo.seek(0)
        except Exception:
            dimensions = None
        if not dimensions or not all(dimensions):
            raise serializers.ValidationError(_("Please upload a valid image."))
        if dimensions[0] * dimensions[1] > 25_000_000:
            raise serializers.ValidationError(_("Pet photos must be 25 megapixels or smaller."))
        return photo

    class Meta:
        model = Pet
        fields = (
            "id",
            "name",
            "species",
            "breed",
            "birth_date",
            "photo",
            "photo_url",
            "notes",
            "bio",
            "city",
            "is_public",
            "created_at",
        )
        read_only_fields = ("id", "created_at")


class PublicPetSerializer(serializers.ModelSerializer):
    owner_username = serializers.CharField(
        source="owner.username",
        read_only=True,
    )
    owner_profile_url = serializers.SerializerMethodField()
    pet_detail_url = serializers.SerializerMethodField()

    def get_pet_detail_url(self, obj):
        return reverse("pet_detail", kwargs={"pk": obj.pk})

    def get_owner_profile_url(self, obj):
        return reverse("user_profile", kwargs={"username": obj.owner.username})

    class Meta:
        model = Pet
        fields = (
            "id",
            "name",
            "species",
            "breed",
            "photo",
            "photo_url",
            "bio",
            "city",
            "owner_username",
            "owner_profile_url",
            "pet_detail_url",
            "created_at",
        )
        read_only_fields = fields


class PublicPetListView(generics.ListAPIView):
    serializer_class = PublicPetSerializer
    permission_classes = [AllowAny]
    authentication_classes = [SessionAuthentication, JWTAuthentication]

    def get_queryset(self):
        queryset = Pet.objects.filter(
            is_public=True
        ).select_related("owner")
        if self.request.user.is_authenticated:
            queryset = queryset.exclude(
                owner_id__in=blocked_user_ids(self.request.user)
            )

        species = self.request.query_params.get("species")
        city = self.request.query_params.get("city")
        search = self.request.query_params.get("search")

        if species in {"cat", "dog", "bird", "other"}:
            queryset = queryset.filter(species=species)

        if city:
            queryset = queryset.filter(
                city__icontains=city.strip()[:100]
            )

        if search:
            queryset = queryset.filter(
                name__icontains=search.strip()[:100]
            )

        return queryset


class PetListCreateView(generics.ListCreateAPIView):
    serializer_class = PetSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def get_queryset(self):
        return Pet.objects.filter(owner=self.request.user)

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class PetDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = PetSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def get_queryset(self):
        return Pet.objects.filter(owner=self.request.user)


class PostSerializer(serializers.ModelSerializer):
    author = serializers.ReadOnlyField(source="author.username")
    image = serializers.ImageField(write_only=True, required=False, allow_null=True)
    image_url = serializers.SerializerMethodField()
    video = serializers.FileField(write_only=True, required=False, allow_null=True)
    video_url = serializers.SerializerMethodField()
    detail_url = serializers.SerializerMethodField()
    author_profile_url = serializers.SerializerMethodField()
    pet = serializers.PrimaryKeyRelatedField(
        queryset=Pet.objects.all(),
        required=False,
        allow_null=True,
    )

    def validate_image(self, image):
        if not image:
            return image
        if image.size > 50 * 1024 * 1024:
            raise serializers.ValidationError(_("Photo and video posts must be 50 MB or smaller."))
        try:
            dimensions = get_image_dimensions(image)
            image.seek(0)
        except Exception:
            dimensions = None
        if not dimensions or not all(dimensions):
            raise serializers.ValidationError(_("Please upload a valid image."))
        if dimensions[0] * dimensions[1] > 25_000_000:
            raise serializers.ValidationError(_("Photos must be 25 megapixels or smaller."))
        return image

    def validate_video(self, video):
        if not video:
            return video
        if video.size > 50 * 1024 * 1024:
            raise serializers.ValidationError(_("Photo and video posts must be 50 MB or smaller."))

        extension = video.name.lower().rsplit(".", 1)[-1] if "." in video.name else ""
        if extension not in {"mp4", "webm"}:
            raise serializers.ValidationError(_("Videos must be MP4 or WEBM files."))

        content_type = getattr(video, "content_type", None)
        allowed_types = {"video/mp4", "video/webm", "application/octet-stream"}
        if content_type and content_type not in allowed_types:
            raise serializers.ValidationError(_("Please upload a valid MP4 or WEBM video."))
        return video

    def validate_pet(self, pet):
        request = self.context.get("request")
        if pet and (request is None or pet.owner_id != request.user.pk):
            raise serializers.ValidationError(_("You can only tag one of your own pets."))
        return pet

    def validate(self, attrs):
        attrs = super().validate(attrs)
        image = attrs.get("image")
        video = attrs.get("video")
        if image and video:
            raise serializers.ValidationError(
                {"video": _("A post can contain a photo or a video, not both.")}
            )
        return attrs

    class Meta:
        model = Post
        fields = (
            "id",
            "author",
            "pet",
            "image",
            "image_url",
            "video",
            "video_url",
            "detail_url",
            "author_profile_url",
            "caption",
            "visibility",
            "created_at",
        )
        read_only_fields = ("id", "author", "image_url", "created_at")

    def get_detail_url(self, obj):
        return reverse("post_detail", kwargs={"pk": obj.pk})

    def get_author_profile_url(self, obj):
        return reverse("user_profile", kwargs={"username": obj.author.username})

    def get_image_url(self, obj):
        request = self.context.get("request")
        if not obj.image:
            return None

        url = reverse("post_media", kwargs={"pk": obj.pk, "kind": "image"})
        return request.build_absolute_uri(url) if request else url

    def get_video_url(self, obj):
        request = self.context.get("request")
        if not obj.video:
            return None

        url = reverse("post_media", kwargs={"pk": obj.pk, "kind": "video"})
        return request.build_absolute_uri(url) if request else url


class PublicPostListView(generics.ListAPIView):
    """Read-only discovery endpoint for public posts."""
    serializer_class = PostSerializer
    permission_classes = [AllowAny]
    authentication_classes = [SessionAuthentication, JWTAuthentication]

    def get_queryset(self):
        return Post.objects.filter(
            visibility=Post.VISIBILITY_PUBLIC
        ).exclude(
            author_id__in=blocked_user_ids(self.request.user)
        ).select_related("author", "pet").order_by("-created_at")[:40]


class PostListCreateView(generics.ListCreateAPIView):
    serializer_class = PostSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def get_queryset(self):
        return visible_posts_for(
            self.request.user
        ).select_related("author", "pet").order_by("-created_at")[:50]

    def perform_create(self, serializer):
        serializer.save(author=self.request.user)
