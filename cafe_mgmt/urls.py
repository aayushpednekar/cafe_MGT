from django.urls import path
from django.contrib.auth import views as auth_views

from . import views

app_name = "cafe_mgmt"

urlpatterns = [
    path(
        "accounts/login/",
        auth_views.LoginView.as_view(template_name="cafe_mgmt/login.html"),
        name="login",
    ),
    path("accounts/logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("", views.dashboard, name="dashboard"),
    path("pos/", views.pos, name="pos"),
    path("orders/", views.orders, name="orders"),
    path("orders/<int:order_id>/status/", views.update_order_status, name="order_status"),
    path("menu/", views.menu, name="menu"),
    path("menu/<int:item_id>/edit/", views.edit_menu_item, name="edit_menu_item"),
    path("inventory/", views.inventory, name="inventory"),
    path("reports/", views.reports, name="reports"),
    path("reports/export/", views.export_orders, name="export_orders"),
]
