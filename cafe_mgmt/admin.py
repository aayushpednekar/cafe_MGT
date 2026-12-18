from django.contrib import admin

from .models import (
    Category,
    InventoryItem,
    MenuItem,
    Order,
    OrderItem,
    StockAdjustment,
)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    search_fields = ["name"]


@admin.register(MenuItem)
class MenuItemAdmin(admin.ModelAdmin):
    list_display = ["name", "category", "price", "is_available", "inventory_item"]
    list_filter = ["category", "is_available"]
    search_fields = ["name", "description"]


@admin.register(InventoryItem)
class InventoryItemAdmin(admin.ModelAdmin):
    list_display = ["name", "quantity", "unit", "reorder_level", "unit_cost"]
    search_fields = ["name"]


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ["name", "quantity", "unit_price"]


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ["id", "customer_name", "status", "order_type", "total", "created_at"]
    list_filter = ["status", "order_type", "payment_method", "created_at"]
    search_fields = ["customer_name", "items__name"]
    inlines = [OrderItemInline]


@admin.register(StockAdjustment)
class StockAdjustmentAdmin(admin.ModelAdmin):
    list_display = ["inventory_item", "change", "reason", "order", "created_at"]
    list_filter = ["created_at"]
    search_fields = ["inventory_item__name", "reason"]
