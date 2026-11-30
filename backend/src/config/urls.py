from django.contrib import admin
from django.urls import include, path

from .views import home, register_view, login_view, dashboard, logout_view
from pets.views import PublicPetListView

urlpatterns = [
    path("", home, name="home"),
    path("kesfet/", lambda request: __import__("django.shortcuts", fromlist=["render"]).render(request, "discover.html"), name="discover"),
    path("register/", register_view, name="register"),
    path("login/", login_view, name="login"),
    path("panelim/", dashboard, name="dashboard"),
    path("cikis/", logout_view, name="logout"),
    path("admin/", admin.site.urls),
    path("api/accounts/", include("accounts.urls")),
    path("api/pets/", include("pets.urls")),
    path("i18n/", include("django.conf.urls.i18n")),
]
