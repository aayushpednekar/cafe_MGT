import json
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Category, InventoryItem, MenuItem, Order, StockAdjustment


class CafeWorkflowTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(
            username="cafe-staff", password="test-password-123"
        )
        self.client.force_login(user)
        self.category = Category.objects.create(name="Coffee")
        self.beans = InventoryItem.objects.create(
            name="Coffee beans",
            unit="g",
            quantity=Decimal("10.00"),
            reorder_level=Decimal("2.00"),
        )
        self.coffee = MenuItem.objects.create(
            category=self.category,
            name="House coffee",
            description="Smooth and chocolatey",
            price=Decimal("100.00"),
            inventory_item=self.beans,
            stock_usage=Decimal("1.00"),
        )

    def test_management_pages_render(self):
        for page in [
            "dashboard",
            "pos",
            "orders",
            "menu",
            "inventory",
            "reports",
        ]:
            with self.subTest(page=page):
                response = self.client.get(reverse(f"cafe_mgmt:{page}"))
                self.assertEqual(response.status_code, 200)

    def test_staff_pages_require_login(self):
        self.client.logout()

        response = self.client.get(reverse("cafe_mgmt:dashboard"))

        self.assertRedirects(
            response,
            f"{reverse('cafe_mgmt:login')}?next={reverse('cafe_mgmt:dashboard')}",
        )

    def test_staff_can_sign_in(self):
        self.client.logout()

        response = self.client.post(
            reverse("cafe_mgmt:login"),
            {"username": "cafe-staff", "password": "test-password-123"},
        )

        self.assertRedirects(response, reverse("cafe_mgmt:dashboard"))

    def test_pos_creates_order_and_deducts_stock(self):
        response = self.client.post(
            reverse("cafe_mgmt:pos"),
            {
                "cart": json.dumps([{"id": self.coffee.pk, "quantity": 2}]),
                "order_type": Order.OrderType.TAKEAWAY,
                "payment_method": Order.PaymentMethod.UPI,
                "customer_name": "Asha",
            },
        )

        self.assertRedirects(response, reverse("cafe_mgmt:orders"))
        order = Order.objects.get()
        self.assertEqual(order.subtotal, Decimal("200.00"))
        self.assertEqual(order.tax, Decimal("10.00"))
        self.assertEqual(order.total, Decimal("210.00"))
        self.assertEqual(order.items.get().quantity, 2)
        self.beans.refresh_from_db()
        self.assertEqual(self.beans.quantity, Decimal("8.00"))
        self.assertEqual(order.stock_adjustments.get().change, Decimal("-2.00"))

    def test_cancelling_order_restores_stock_once(self):
        self.client.post(
            reverse("cafe_mgmt:pos"),
            {
                "cart": json.dumps([{"id": self.coffee.pk, "quantity": 3}]),
                "order_type": Order.OrderType.DINE_IN,
                "table_number": "4",
                "payment_method": Order.PaymentMethod.CASH,
            },
        )
        order = Order.objects.get()

        response = self.client.post(
            reverse("cafe_mgmt:order_status", args=[order.pk]),
            {"status": Order.Status.CANCELLED},
        )
        self.assertRedirects(response, reverse("cafe_mgmt:orders"))
        self.beans.refresh_from_db()
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.CANCELLED)
        self.assertEqual(self.beans.quantity, Decimal("10.00"))
        self.assertEqual(order.stock_adjustments.count(), 2)

        self.client.post(
            reverse("cafe_mgmt:order_status", args=[order.pk]),
            {"status": Order.Status.CANCELLED},
        )
        self.beans.refresh_from_db()
        self.assertEqual(self.beans.quantity, Decimal("10.00"))

    def test_pos_rejects_order_exceeding_available_stock(self):
        response = self.client.post(
            reverse("cafe_mgmt:pos"),
            {
                "cart": json.dumps([{"id": self.coffee.pk, "quantity": 11}]),
                "order_type": Order.OrderType.TAKEAWAY,
                "payment_method": Order.PaymentMethod.CASH,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Order.objects.exists())
        self.beans.refresh_from_db()
        self.assertEqual(self.beans.quantity, Decimal("10.00"))
        self.assertContains(response, "Not enough Coffee beans in stock")

    def test_inventory_adjustment_cannot_make_stock_negative(self):
        response = self.client.post(
            reverse("cafe_mgmt:inventory"),
            {
                "action": "adjust",
                "inventory_item": self.beans.pk,
                "change": "-11",
                "reason": "Damaged stock",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.beans.refresh_from_db()
        self.assertEqual(self.beans.quantity, Decimal("10.00"))
        self.assertEqual(StockAdjustment.objects.count(), 0)

    def test_report_export_contains_order_details(self):
        order = Order.objects.create(
            customer_name="Asha",
            order_type=Order.OrderType.TAKEAWAY,
            payment_method=Order.PaymentMethod.CASH,
            status=Order.Status.COMPLETED,
            subtotal=Decimal("100.00"),
            tax=Decimal("5.00"),
            total=Decimal("105.00"),
        )
        order.items.create(
            menu_item=self.coffee,
            name="House coffee",
            quantity=1,
            unit_price=Decimal("100.00"),
        )

        response = self.client.get(reverse("cafe_mgmt:export_orders"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv")
        self.assertContains(response, "House coffee")
        self.assertContains(response, "Asha")

    def test_reports_show_best_sellers_for_completed_orders(self):
        order = Order.objects.create(
            order_type=Order.OrderType.TAKEAWAY,
            payment_method=Order.PaymentMethod.CASH,
            status=Order.Status.COMPLETED,
            subtotal=Decimal("200.00"),
            tax=Decimal("10.00"),
            total=Decimal("210.00"),
        )
        order.items.create(
            menu_item=self.coffee,
            name="House coffee",
            quantity=2,
            unit_price=Decimal("100.00"),
        )

        response = self.client.get(reverse("cafe_mgmt:reports"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "House coffee")
        self.assertContains(response, "2 sold")
