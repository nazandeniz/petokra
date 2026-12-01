
from django.urls import path

from .views import (
    PetListCreateView,
    PetDetailView,
    PublicPetListView,
    PostListCreateView,
    PublicPostListView,
)

urlpatterns = [
    path("discover/", PublicPetListView.as_view(), name="pet-discover"),
    path("", PetListCreateView.as_view(), name="pet-list-create"),
    path("<int:pk>/", PetDetailView.as_view(), name="pet-detail"),
    path("posts/discover/", PublicPostListView.as_view(), name="post-discover"),
    path("posts/", PostListCreateView.as_view(), name="post-list-create"),
]
