from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from face_makeup.views import home_page


urlpatterns = [
    path("", home_page, name="home_page"),
    path("admin/", admin.site.urls),

    path(
        "makeup/",
        include("face_makeup.urls")
    ),
]

if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT
    )
