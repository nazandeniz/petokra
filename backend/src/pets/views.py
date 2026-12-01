from django.utils.translation import gettext as _

from rest_framework import generics, serializers
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.authentication import SessionAuthentication
from rest_framework_simplejwt.authentication import JWTAuthentication

from django.db.models import Q
from .models import Pet, Post, UserBlock


class PetSerializer(serializers.ModelSerializer):
    def validate_photo(self, photo):
        if photo and photo.size > 8 * 1024 * 1024:
            raise serializers.ValidationError(_("Pet photos must be 8 MB or smaller."))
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
            pairs = UserBlock.objects.filter(
                Q(blocker=self.request.user) | Q(blocked=self.request.user)
            ).values_list("blocker_id", "blocked_id")
            hidden_ids = {
                user_id for blocker_id, blocked_id in pairs
                for user_id in (blocker_id, blocked_id)
                if user_id != self.request.user.pk
            }
            queryset = queryset.exclude(owner_id__in=hidden_ids)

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
    image_url = serializers.SerializerMethodField()
    pet = serializers.PrimaryKeyRelatedField(
        queryset=Pet.objects.all(),
        required=False,
        allow_null=True,
    )

    def validate_pet(self, pet):
        request = self.context.get("request")
        if pet and (request is None or pet.owner_id != request.user.pk):
            raise serializers.ValidationError(_("You can only tag one of your own pets."))
        return pet

    class Meta:
        model = Post
        fields = (
            "id",
            "author",
            "pet",
            "image",
            "image_url",
            "caption",
            "created_at",
        )
        read_only_fields = ("id", "author", "image_url", "created_at")

    def get_image_url(self, obj):
        request = self.context.get("request")
        if not obj.image:
            return None

        url = obj.image.url
        return request.build_absolute_uri(url) if request else url


class PostListCreateView(generics.ListCreateAPIView):
    serializer_class = PostSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def get_queryset(self):
        pairs = UserBlock.objects.filter(
            Q(blocker=self.request.user) | Q(blocked=self.request.user)
        ).values_list("blocker_id", "blocked_id")
        hidden_ids = {
            user_id for blocker_id, blocked_id in pairs
            for user_id in (blocker_id, blocked_id)
            if user_id != self.request.user.pk
        }
        return Post.objects.exclude(author_id__in=hidden_ids).select_related(
            "author", "pet"
        ).order_by("-created_at")

    def perform_create(self, serializer):
        serializer.save(author=self.request.user)
