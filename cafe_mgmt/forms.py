from django import forms

from .models import Category, InventoryItem, MenuItem


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name"]


class MenuItemForm(forms.ModelForm):
    class Meta:
        model = MenuItem
        fields = [
            "name",
            "category",
            "description",
            "price",
            "inventory_item",
            "stock_usage",
            "is_available",
        ]
        widgets = {
            "description": forms.TextInput(attrs={"placeholder": "A short description"}),
            "price": forms.NumberInput(attrs={"step": "0.01", "min": "0.01"}),
            "stock_usage": forms.NumberInput(attrs={"step": "0.01", "min": "0.01"}),
        }


class InventoryItemForm(forms.ModelForm):
    class Meta:
        model = InventoryItem
        fields = ["name", "unit", "quantity", "reorder_level", "unit_cost"]
        widgets = {
            "quantity": forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
            "reorder_level": forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
            "unit_cost": forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
        }


class StockAdjustmentForm(forms.Form):
    inventory_item = forms.ModelChoiceField(queryset=InventoryItem.objects.none())
    change = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        help_text="Use a positive number for a delivery, or a negative number for waste.",
    )
    reason = forms.CharField(max_length=160, initial="Stock count adjustment")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["inventory_item"].queryset = InventoryItem.objects.all()
