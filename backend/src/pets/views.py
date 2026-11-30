
from rest_framework import generics, serializers
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated

from .models import Pet, Post


class PetSerializer(serializers.ModelSerializer):
    class Meta:
        model = Pet
        fields = (
            "id",
            "name",
            "species",
            "breed",
            "birth_date",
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

    def get_queryset(self):
        queryset = Pet.objects.filter(
            is_public=True
        ).select_related("owner")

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

    def get_queryset(self):
        return Pet.objects.filter(owner=self.request.user)

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class PetDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = PetSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Pet.objects.filter(owner=self.request.user)


class PostSerializer(serializers.ModelSerializer):
    author = serializers.ReadOnlyField(source="author.username")
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = Post
        fields = (
            "id",
            "author",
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
        return Post.objects.select_related("author").order_by("-created_at")

    def perform_create(self, serializer):
        serializer.save(author=self.request.user)
