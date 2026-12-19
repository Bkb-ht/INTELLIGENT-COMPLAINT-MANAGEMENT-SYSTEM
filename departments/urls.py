"""URL routes for departments app."""

from django.urls import path
from . import views

app_name = "departments"

urlpatterns = [
    path("", views.department_list_view, name="list"),
    path("create/", views.department_create_view, name="create"),
    path("<int:pk>/edit/", views.department_edit_view, name="edit"),
    path("categories/create/", views.category_create_view, name="category_create"),
    path("categories/<int:pk>/edit/", views.category_edit_view, name="category_edit"),
]
