from django.urls import path
from . import views

app_name = "weddings"
urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("economy/", views.economy, name="economy"),
    path("api/economy/", views.economy_plan, name="economy_plan"),
    path("api/state/", views.state, name="state"),
    path("api/profile/", views.profile, name="profile"),
    path("api/checklist/", views.generate_checklist, name="checklist"),
    path("api/export/", views.export_data, name="export"),
    path("api/packages/", views.save_package, name="save_package"),
    path("api/packages/<uuid:package_id>/", views.package_detail, name="package_detail"),
    path("api/packages/<uuid:package_id>/export/", views.package_export, name="package_export"),
    path("api/<str:kind>/", views.records, name="records"),
    path("api/<str:kind>/<uuid:record_id>/", views.records, name="record"),
]
