document.addEventListener("DOMContentLoaded", () => {
  const orderForm = document.getElementById("order-form");
  if (orderForm) {
    const cart = new Map();
    const lines = document.getElementById("cart-lines");
    const cartCount = document.getElementById("cart-count");
    const cartData = document.getElementById("cart-data");
    const checkout = document.getElementById("checkout-button");
    const taxRate = Number(document.querySelector('meta[name="tax-rate"]')?.content || 5) / 100;
    const formatMoney = (value) => `₹${value.toFixed(2)}`;

    function renderCart() {
      const entries = [...cart.values()];
      cartCount.textContent = entries.reduce((sum, item) => sum + item.quantity, 0);
      cartData.value = JSON.stringify(entries.map(({ id, quantity }) => ({ id, quantity })));
      checkout.disabled = entries.length === 0;
      if (!entries.length) {
        lines.innerHTML = '<div class="cart-empty"><span>🧺</span><strong>Nothing in the basket yet</strong><p>Tap a menu favourite to add it here.</p></div>';
      } else {
        lines.innerHTML = entries.map((item) => `
          <div class="cart-line">
            <div class="cart-item-copy"><strong>${escapeHTML(item.name)}</strong><small>${formatMoney(item.price)} each</small></div>
            <div class="quantity-control"><button type="button" data-cart-action="decrease" data-id="${item.id}" aria-label="Remove one ${escapeHTML(item.name)}">−</button><span>${item.quantity}</span><button type="button" data-cart-action="increase" data-id="${item.id}" aria-label="Add one ${escapeHTML(item.name)}">＋</button></div>
            <strong class="cart-line-total">${formatMoney(item.price * item.quantity)}</strong>
          </div>`).join("");
      }
      const subtotal = entries.reduce((sum, item) => sum + item.price * item.quantity, 0);
      const tax = Math.round((subtotal * taxRate + Number.EPSILON) * 100) / 100;
      document.getElementById("cart-subtotal").textContent = formatMoney(subtotal);
      document.getElementById("cart-tax").textContent = formatMoney(tax);
      document.getElementById("cart-total").textContent = formatMoney(subtotal + tax);
    }

    function escapeHTML(value) {
      return String(value).replace(/[&<>"']/g, (char) => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
      })[char]);
    }

    document.querySelectorAll(".product-card").forEach((card) => {
      card.addEventListener("click", () => {
        const id = Number(card.dataset.itemId);
        const current = cart.get(id);
        const nextQuantity = (current?.quantity || 0) + 1;
        if (card.dataset.stock !== "unlimited") {
          const available = Math.floor(Number(card.dataset.stock) / Number(card.dataset.usage));
          if (nextQuantity > available) {
            window.alert(`Only ${available} ${card.dataset.name} can be made with current stock.`);
            return;
          }
        }
        cart.set(id, {
          id,
          name: card.dataset.name,
          price: Number(card.dataset.price),
          quantity: nextQuantity,
        });
        renderCart();
      });
    });

    lines.addEventListener("click", (event) => {
      const button = event.target.closest("[data-cart-action]");
      if (!button) return;
      const item = cart.get(Number(button.dataset.id));
      if (!item) return;
      item.quantity += button.dataset.cartAction === "increase" ? 1 : -1;
      if (item.quantity <= 0) cart.delete(item.id);
      renderCart();
    });

    const search = document.getElementById("menu-search");
    const filterButtons = document.querySelectorAll("[data-category-filter]");
    let activeCategory = "all";
    function filterMenu() {
      const query = search.value.trim().toLowerCase();
      let visible = 0;
      document.querySelectorAll(".product-card").forEach((card) => {
        const matches = (activeCategory === "all" || card.dataset.category === activeCategory)
          && card.textContent.toLowerCase().includes(query);
        card.hidden = !matches;
        if (matches) visible += 1;
      });
      document.querySelectorAll(".pos-category").forEach((section) => {
        section.hidden = activeCategory !== "all" && section.dataset.category !== activeCategory;
        if (query && !section.querySelector(".product-card:not([hidden])")) section.hidden = true;
      });
      document.getElementById("no-search-results").hidden = visible > 0;
    }
    search.addEventListener("input", filterMenu);
    filterButtons.forEach((button) => button.addEventListener("click", () => {
      activeCategory = button.dataset.categoryFilter;
      filterButtons.forEach((candidate) => candidate.classList.toggle("selected", candidate === button));
      filterMenu();
    }));
    document.getElementById("order-type").addEventListener("change", (event) => {
      const tableField = document.getElementById("table-field");
      const tableInput = document.getElementById("table-number");
      const isDineIn = event.target.value === "dine_in";
      tableField.hidden = !isDineIn;
      tableInput.required = isDineIn;
    });
    orderForm.addEventListener("submit", (event) => {
      if (!cart.size) {
        event.preventDefault();
        window.alert("Add at least one menu item to the order.");
      }
    });
  }

  document.querySelectorAll("form[data-confirm]").forEach((form) => {
    form.addEventListener("submit", (event) => {
      if (!window.confirm(form.dataset.confirm)) event.preventDefault();
    });
  });
});
