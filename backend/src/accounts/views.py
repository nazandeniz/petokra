
from django.contrib.auth import get_user_model

from rest_framework import generics, serializers
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser

from .models import UserProfile

User = get_user_model()


# --------------------------------------------------
# KULLANICI KAYIT
# --------------------------------------------------

class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True,
        min_length=8,
    )

    class Meta:
        model = User
        fields = ("id", "username", "email", "password")

    def create(self, validated_data):
        return User.objects.create_user(**validated_data)


class RegisterView(generics.CreateAPIView):
    queryset = User.objects.all()
    serializer_class = RegisterSerializer
    permission_classes = [AllowAny]


# --------------------------------------------------
# PROFİL SERIALIZER
# --------------------------------------------------

class UserProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserProfile
        fields = ("avatar", "bio")
        
    def to_representation(self, instance):
        data = super().to_representation(instance)

        request = self.context.get("request")

        if instance.avatar and request:
            data["avatar"] = request.build_absolute_uri(
                instance.avatar.url
            )

        return data


# --------------------------------------------------
# GİRİŞ YAPAN KULLANICI BİLGİLERİ
# --------------------------------------------------

class MeSerializer(serializers.ModelSerializer):
    profile = UserProfileSerializer(read_only=True)

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "email",
            "profile",
        )
        read_only_fields = fields


class MeView(generics.RetrieveAPIView):
    serializer_class = MeSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return self.request.user


# --------------------------------------------------
# PROFİL GÜNCELLEME
# --------------------------------------------------

class ProfileUpdateView(generics.RetrieveUpdateAPIView):
    serializer_class = UserProfileSerializer
    permission_classes = [IsAuthenticated]

    parser_classes = [
        MultiPartParser,
        FormParser,
        JSONParser,
    ]

    def get_object(self):
        profile, created = UserProfile.objects.get_or_create(
            user=self.request.user,
        )
        return profile
