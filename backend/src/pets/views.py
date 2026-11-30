from rest_framework import generics, serializers
from rest_framework.permissions import AllowAny, IsAuthenticated

from .models import Pet


class PetSerializer(serializers.ModelSerializer):
    class Meta:
        model = Pet
        fields = (
            "id", "name", "species", "breed", "birth_date",
            "photo_url", "notes", "bio", "city", "is_public", "created_at",
        )
        read_only_fields = ("id", "created_at")


class PublicPetSerializer(serializers.ModelSerializer):
    owner_username = serializers.CharField(source="owner.username", read_only=True)

    class Meta:
        model = Pet
        fields = ("id", "name", "species", "breed", "photo_url", "bio", "city", "owner_username", "created_at")
        read_only_fields = fields


class PublicPetListView(generics.ListAPIView):
    serializer_class = PublicPetSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        queryset = Pet.objects.filter(is_public=True).select_related("owner")
        species = self.request.query_params.get("species")
        city = self.request.query_params.get("city")
        search = self.request.query_params.get("search")

        if species in {"cat", "dog", "bird", "other"}:
            queryset = queryset.filter(species=species)
        if city:
            queryset = queryset.filter(city__icontains=city.strip()[:100])
        if search:
            queryset = queryset.filter(name__icontains=search.strip()[:100])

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
