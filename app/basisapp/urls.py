from django.urls import path

from . import views

app_name = "basisapp"

urlpatterns = [
    path("", views.startseite, name="start"),
]
