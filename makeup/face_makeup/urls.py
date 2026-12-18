from django.urls import path
from . import views


urlpatterns = [
    path("", views.home_page, name="home_page"),
    path("styles/<slug:style>/", views.style_page, name="style_page"),
    path("salons/", views.salons_page, name="salons_page"),
    path("salons/<int:salon_id>/", views.salon_detail, name="salon_detail"),
    path("shop/", views.shop_page, name="shop_page"),
    path(
        "studio/",
        views.upload_page,
        name="upload_page"
    ),

    path(
        "process/",
        views.process_makeup,
        name="process_makeup"
    ),
]
