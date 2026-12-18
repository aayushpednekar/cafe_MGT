import csv
import json
from datetime import timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction
from django.db.models import Count, F, Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_date

from .forms import (
    CategoryForm,
    InventoryItemForm,
    MenuItemForm,
    StockAdjustmentForm,
)
from .models import Category, InventoryItem, MenuItem, Order, OrderItem, StockAdjustment

TAX_RATE = Decimal("0.05")
CENT = Decimal("0.01")


@login_required
def dashboard(request):
    today = timezone.localdate()
    today_orders = Order.objects.filter(created_at__date=today).exclude(
        status=Order.Status.CANCELLED
    )
    completed_today = today_orders.filter(status=Order.Status.COMPLETED)
    active_orders = Order.objects.exclude(
        status__in=[Order.Status.COMPLETED, Order.Status.CANCELLED]
    )
    daily_sales = []
    for offset in range(6, -1, -1):
        day = today - timedelta(days=offset)
        total = (
            Order.objects.filter(
                created_at__date=day, status=Order.Status.COMPLETED
            ).aggregate(value=Sum("total"))["value"]
            or Decimal("0.00")
        )
        daily_sales.append(
            {"label": day.strftime("%a"), "date": day.isoformat(), "total": float(total)}
        )
    max_sales = max((day["total"] for day in daily_sales), default=0) or 1
    for day in daily_sales:
        day["height"] = max(5, round(day["total"] / max_sales * 100))

    top_items = (
        OrderItem.objects.filter(
            order__created_at__date=today, order__status=Order.Status.COMPLETED
        )
        .values("name")
        .annotate(sold=Sum("quantity"))
        .order_by("-sold")[:4]
    )
    context = {
        "today": today,
        "today_revenue": completed_today.aggregate(value=Sum("total"))["value"]
        or Decimal("0.00"),
        "today_orders": today_orders.count(),
        "active_orders": active_orders.count(),
        "low_stock": InventoryItem.objects.filter(quantity__lte=F("reorder_level")),
        "recent_orders": Order.objects.prefetch_related("items")[:6],
        "daily_sales": daily_sales,
        "top_items": top_items,
        "menu_count": MenuItem.objects.filter(is_available=True).count(),
    }
    return render(request, "cafe_mgmt/dashboard.html", context)

@login_required
def pos(request):
    categories = Category.objects.prefetch_related("menu_items").all()
    if request.method == "POST":
        try:
            cart = json.loads(request.POST.get("cart", ""))
            if not isinstance(cart, list) or not cart:
                raise ValueError("Add at least one item before placing the order.")

            quantities = {}
            for line in cart:
                if not isinstance(line, dict):
                    raise ValueError("The order contains an invalid item.")
                item_id = line.get("id")
                quantity = line.get("quantity")
                if type(item_id) is not int or type(quantity) is not int:
                    raise ValueError("Each item must have a valid ID and whole-number quantity.")
                if item_id <= 0 or quantity <= 0 or quantity > 50:
                    raise ValueError("Each item quantity must be between 1 and 50.")
                quantities[item_id] = quantities.get(item_id, 0) + quantity
            if any(quantity > 50 for quantity in quantities.values()):
                raise ValueError("An item cannot be ordered more than 50 times.")

            order_type = request.POST.get("order_type", Order.OrderType.DINE_IN)
            payment_method = request.POST.get("payment_method", Order.PaymentMethod.CASH)
            if order_type not in Order.OrderType.values:
                raise ValueError("Choose a valid order type.")
            if payment_method not in Order.PaymentMethod.values:
                raise ValueError("Choose a valid payment method.")
            table_number = request.POST.get("table_number", "").strip()[:12]
            if order_type == Order.OrderType.DINE_IN and not table_number:
                raise ValueError("Enter a table number for dine-in orders.")

            with transaction.atomic():
                menu_items = list(
                    MenuItem.objects.select_for_update()
                    .filter(pk__in=quantities, is_available=True)
                    .select_related("inventory_item")
                )
                if len(menu_items) != len(quantities):
                    raise ValueError("One or more selected items are no longer available.")
                item_map = {item.pk: item for item in menu_items}
                stock_needs = {}
                for item_id, quantity in quantities.items():
                    item = item_map[item_id]
                    if item.inventory_item_id:
                        stock_needs[item.inventory_item_id] = (
                            item.inventory_item,
                            stock_needs.get(item.inventory_item_id, (None, Decimal("0")))[1]
                            + item.stock_usage * quantity,
                        )
                for inventory, needed in stock_needs.values():
                    inventory = InventoryItem.objects.select_for_update().get(pk=inventory.pk)
                    if inventory.quantity < needed:
                        raise ValueError(
                            f"Not enough {inventory.name} in stock "
                            f"({inventory.quantity:g} {inventory.unit} available)."
                        )

                subtotal = sum(
                    (item_map[item_id].price * quantity for item_id, quantity in quantities.items()),
                    Decimal("0.00"),
                )
                tax = (subtotal * TAX_RATE).quantize(CENT, rounding=ROUND_HALF_UP)
                order = Order.objects.create(
                    customer_name=request.POST.get("customer_name", "").strip()[:100],
                    table_number=table_number
                    if order_type == Order.OrderType.DINE_IN
                    else "",
                    order_type=order_type,
                    payment_method=payment_method,
                    subtotal=subtotal,
                    tax=tax,
                    total=subtotal + tax,
                )
                for item_id, quantity in quantities.items():
                    item = item_map[item_id]
                    OrderItem.objects.create(
                        order=order,
                        menu_item=item,
                        name=item.name,
                        quantity=quantity,
                        unit_price=item.price,
                    )
                for inventory_id, (inventory, needed) in stock_needs.items():
                    inventory = InventoryItem.objects.get(pk=inventory_id)
                    inventory.quantity -= needed
                    inventory.save(update_fields=["quantity", "updated_at"])
                    StockAdjustment.objects.create(
                        inventory_item=inventory,
                        change=-needed,
                        reason=f"Sale #{order.pk:05d}",
                        order=order,
                    )

            messages.success(request, f"Order #{order.pk:05d} placed successfully.")
            return redirect("cafe_mgmt:orders")
        except (ValueError, TypeError, json.JSONDecodeError, InvalidOperation) as error:
            messages.error(request, str(error) or "Please check the order and try again.")

    items = MenuItem.objects.filter(is_available=True).select_related(
        "category", "inventory_item"
    )
    return render(
        request,
        "cafe_mgmt/pos.html",
        {
            "categories": categories,
            "items": items,
            "tax_rate": int(TAX_RATE * 100),
        },
    )


@login_required
def orders(request):
    selected_status = request.GET.get("status", "")
    search = request.GET.get("q", "").strip()
    queryset = Order.objects.prefetch_related("items")
    if selected_status in Order.Status.values:
        queryset = queryset.filter(status=selected_status)
    if search:
        if search.startswith("#"):
            search = search[1:]
        if search.isdigit():
            queryset = queryset.filter(pk=int(search))
        else:
            queryset = queryset.filter(
                Q(customer_name__icontains=search)
                | Q(items__name__icontains=search)
            ).distinct()
    return render(
        request,
        "cafe_mgmt/orders.html",
        {
            "orders": queryset[:100],
            "selected_status": selected_status,
            "search": request.GET.get("q", ""),
            "statuses": Order.Status.choices,
        },
    )


@login_required
@transaction.atomic
def update_order_status(request, order_id):
    if request.method != "POST":
        return redirect("cafe_mgmt:orders")
    order = get_object_or_404(Order.objects.select_for_update(), pk=order_id)
    next_status = request.POST.get("status")
    transitions = {
        Order.Status.PLACED: {Order.Status.PREPARING, Order.Status.CANCELLED},
        Order.Status.PREPARING: {Order.Status.READY, Order.Status.CANCELLED},
        Order.Status.READY: {Order.Status.COMPLETED, Order.Status.CANCELLED},
    }
    if next_status not in transitions.get(order.status, set()):
        messages.error(request, "That order status change is not allowed.")
        return redirect("cafe_mgmt:orders")
    if next_status == Order.Status.CANCELLED:
        for adjustment in order.stock_adjustments.select_related("inventory_item"):
            inventory = InventoryItem.objects.select_for_update().get(
                pk=adjustment.inventory_item_id
            )
            inventory.quantity -= adjustment.change
            inventory.save(update_fields=["quantity", "updated_at"])
            StockAdjustment.objects.create(
                inventory_item=inventory,
                change=-adjustment.change,
                reason=f"Cancellation refund for order #{order.pk:05d}",
                order=order,
            )
    order.status = next_status
    order.save(update_fields=["status", "updated_at"])
    messages.success(request, f"Order #{order.pk:05d} marked {order.get_status_display().lower()}.")
    return redirect("cafe_mgmt:orders")


@login_required
def menu(request):
    category_form = CategoryForm()
    item_form = MenuItemForm()
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "category":
            category_form = CategoryForm(request.POST)
            if category_form.is_valid():
                category_form.save()
                messages.success(request, "Menu category created.")
                return redirect("cafe_mgmt:menu")
        elif action == "item":
            item_form = MenuItemForm(request.POST)
            if item_form.is_valid():
                item_form.save()
                messages.success(request, "Menu item added.")
                return redirect("cafe_mgmt:menu")
        elif action == "toggle":
            item = get_object_or_404(MenuItem, pk=request.POST.get("item_id"))
            item.is_available = not item.is_available
            item.save(update_fields=["is_available"])
            messages.success(
                request,
                f"{item.name} is now {'available' if item.is_available else 'hidden from the POS'}.",
            )
            return redirect("cafe_mgmt:menu")

    return render(
        request,
        "cafe_mgmt/menu.html",
        {
            "categories": Category.objects.annotate(item_count=Count("menu_items")),
            "items": MenuItem.objects.select_related("category", "inventory_item"),
            "category_form": category_form,
            "item_form": item_form,
        },
    )


@login_required
def edit_menu_item(request, item_id):
    item = get_object_or_404(MenuItem, pk=item_id)
    form = MenuItemForm(request.POST or None, instance=item)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"{item.name} updated.")
        return redirect("cafe_mgmt:menu")
    return render(
        request, "cafe_mgmt/edit_menu_item.html", {"form": form, "item": item}
    )


@login_required
def inventory(request):
    item_form = InventoryItemForm()
    adjustment_form = StockAdjustmentForm()
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "create":
            item_form = InventoryItemForm(request.POST)
            if item_form.is_valid():
                with transaction.atomic():
                    item = item_form.save()
                    if item.quantity:
                        StockAdjustment.objects.create(
                            inventory_item=item,
                            change=item.quantity,
                            reason="Opening stock",
                        )
                messages.success(request, f"{item.name} added to inventory.")
                return redirect("cafe_mgmt:inventory")
        elif action == "adjust":
            adjustment_form = StockAdjustmentForm(request.POST)
            if adjustment_form.is_valid():
                change = adjustment_form.cleaned_data["change"]
                if change == 0:
                    adjustment_form.add_error("change", "Enter a non-zero adjustment.")
                else:
                    with transaction.atomic():
                        item = InventoryItem.objects.select_for_update().get(
                            pk=adjustment_form.cleaned_data["inventory_item"].pk
                        )
                        if item.quantity + change < 0:
                            adjustment_form.add_error(
                                "change", "Adjustment cannot reduce stock below zero."
                            )
                        else:
                            item.quantity += change
                            item.save(update_fields=["quantity", "updated_at"])
                            StockAdjustment.objects.create(
                                inventory_item=item,
                                change=change,
                                reason=adjustment_form.cleaned_data["reason"],
                            )
                            messages.success(request, f"{item.name} stock updated.")
                            return redirect("cafe_mgmt:inventory")

    return render(
        request,
        "cafe_mgmt/inventory.html",
        {
            "items": InventoryItem.objects.annotate(
                linked_menu_count=Count("menu_items")
            ),
            "low_stock_count": InventoryItem.objects.filter(
                quantity__lte=F("reorder_level")
            ).count(),
            "adjustments": StockAdjustment.objects.select_related("inventory_item")[:8],
            "item_form": item_form,
            "adjustment_form": adjustment_form,
        },
    )


def _report_orders(request):
    today = timezone.localdate()
    start = parse_date(request.GET.get("start", "")) or today - timedelta(days=6)
    end = parse_date(request.GET.get("end", "")) or today
    if start > end:
        start, end = end, start
    queryset = Order.objects.filter(
        created_at__date__gte=start, created_at__date__lte=end
    ).exclude(status=Order.Status.CANCELLED)
    return start, end, queryset


@login_required
def reports(request):
    start, end, queryset = _report_orders(request)
    completed = queryset.filter(status=Order.Status.COMPLETED)
    daily_rows = []
    for offset in range((end - start).days + 1):
        day = start + timedelta(days=offset)
        day_orders = completed.filter(created_at__date=day)
        daily_rows.append(
            {
                "date": day,
                "orders": day_orders.count(),
                "revenue": day_orders.aggregate(value=Sum("total"))["value"]
                or Decimal("0.00"),
            }
        )
    context = {
        "start": start,
        "end": end,
        "total_orders": queryset.count(),
        "completed_orders": completed.count(),
        "revenue": completed.aggregate(value=Sum("total"))["value"] or Decimal("0.00"),
        "average_order": completed.aggregate(value=Sum("total"))["value"]
        / completed.count()
        if completed.exists()
        else Decimal("0.00"),
        "daily_rows": daily_rows,
        "top_items": (
            OrderItem.objects.filter(
                order__in=completed
            )
            .values("name")
            .annotate(
                quantity_sold=Sum("quantity"),
                revenue=Sum(F("unit_price") * F("quantity")),
            )
            .order_by("-quantity")[:5]
        ),
    }
    return render(request, "cafe_mgmt/reports.html", context)


@login_required
def export_orders(request):
    start, end, queryset = _report_orders(request)
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = (
        f'attachment; filename="cafe-orders-{start.isoformat()}-{end.isoformat()}.csv"'
    )
    writer = csv.writer(response)
    writer.writerow(
        ["Order", "Date", "Customer", "Order type", "Payment", "Status", "Subtotal", "Tax", "Total", "Items"]
    )
    for order in queryset.prefetch_related("items"):
        writer.writerow(
            [
                f"#{order.pk:05d}",
                timezone.localtime(order.created_at).strftime("%Y-%m-%d %H:%M"),
                order.customer_name,
                order.get_order_type_display(),
                order.get_payment_method_display(),
                order.get_status_display(),
                order.subtotal,
                order.tax,
                order.total,
                ", ".join(f"{line.quantity} x {line.name}" for line in order.items.all()),
            ]
        )
    return response
