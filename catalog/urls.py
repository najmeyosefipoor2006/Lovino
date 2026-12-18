from django.urls import path

from . import views

app_name = "catalog"

urlpatterns = [
    path(
        "services/",
        views.service_list,
        name="service_list",
    ),
    path(
        "services/<int:pk>/",
        views.service_detail,
        name="service_detail",
    ),
    path(
    "planner/",
    views.wedding_planner,
    name="wedding_planner",
    ),

    
]
