/* ==========================================================================
   SOA Sales Portal — Client Workflow Orchestrator
   Gọi trực tiếp 3 dịch vụ SOA qua HTTP REST + CORS:
     - Product Service (:8001): GET /products, PUT /products/:id
     - Order Service   (:8002): GET/POST /orders, POST /order_items, PUT /orders/:id
     - Report Service  (:8003): GET/POST /reports/orders, GET /reports/orders/:id,
                                GET/POST /reports/products, GET /reports/products/:id
   ========================================================================== */

(() => {
  "use strict";

  const DEFAULT_CONFIG = {
    productUrl: "http://127.0.0.1:8001",
    orderUrl: "http://127.0.0.1:8002",
    reportUrl: "http://127.0.0.1:8003",
  };

  const state = {
    config: loadConfig(),
    products: [],
    orders: [],
    orderReports: [],
    productReports: [],
    orderReportsSummary: null,
    productReportsSummary: null,
    cart: [], // [{product_id, sku, name, unit_price, unit_cost, quantity, stock_quantity}]
    apiLogs: [],
    logFilter: "all",
    activeTab: "shop",
    fulfillTargetOrderId: null,
    charts: {
      finance: null,
      share: null,
    },
  };

  // ---------- Helpers ----------
  function loadConfig() {
    try {
      const saved = JSON.parse(localStorage.getItem("soa_sales_config") || "null");
      if (saved && saved.productUrl && saved.orderUrl && saved.reportUrl) {
        return {
          productUrl: saved.productUrl.replace(/\/+$/, ""),
          orderUrl: saved.orderUrl.replace(/\/+$/, ""),
          reportUrl: saved.reportUrl.replace(/\/+$/, ""),
        };
      }
    } catch (_) {
      // Ignore storage errors
    }
    return { ...DEFAULT_CONFIG };
  }

  function saveConfig(cfg) {
    state.config = {
      productUrl: cfg.productUrl.replace(/\/+$/, ""),
      orderUrl: cfg.orderUrl.replace(/\/+$/, ""),
      reportUrl: cfg.reportUrl.replace(/\/+$/, ""),
    };
    localStorage.setItem("soa_sales_config", JSON.stringify(state.config));
    syncSwaggerLinks();
  }

  function formatVND(val) {
    const num = Number(val || 0);
    return new Intl.NumberFormat("vi-VN").format(Math.round(num)) + " đ";
  }

  function formatDateTime(iso) {
    if (!iso) return "—";
    try {
      return new Date(iso).toLocaleString("vi-VN", {
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
      });
    } catch (_) {
      return iso;
    }
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function showToast(message, type = "info") {
    const container = document.getElementById("toast-container");
    const toast = document.createElement("div");
    toast.className = `toast toast-${type}`;
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => {
      toast.style.opacity = "0";
      setTimeout(() => toast.remove(), 220);
    }, 3800);
  }

  function detectServiceTag(url) {
    if (url.startsWith(state.config.productUrl)) return "product";
    if (url.startsWith(state.config.orderUrl)) return "order";
    if (url.startsWith(state.config.reportUrl)) return "report";
    return "other";
  }

  // ---------- Core API Caller + Live Trace ----------
  let reportToken = "";

  async function apiCall(method, url, body = null, stepLabel = "") {
    const started = performance.now();
    const opts = {
      method,
      headers: { Accept: "application/json" },
    };
    if (reportToken && new URL(url).origin === new URL(state.config.reportUrl).origin) {
      opts.headers.Authorization = `Bearer ${reportToken}`;
    }
    if (body !== null) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }

    let statusCode = 0;
    let responseData = null;
    let ok = false;

    try {
      const resp = await fetch(url, opts);
      statusCode = resp.status;
      ok = resp.ok;
      const text = await resp.text();
      try {
        responseData = text ? JSON.parse(text) : null;
      } catch (_) {
        responseData = text;
      }
    } catch (err) {
      responseData = { error: `Lỗi kết nối mạng tới ${url}: ${err.message}` };
    }

    const durationMs = Math.round(performance.now() - started);
    pushApiLog({
      id: Date.now() + Math.random(),
      timestamp: new Date().toLocaleTimeString("vi-VN"),
      service: detectServiceTag(url),
      method,
      url,
      stepLabel,
      statusCode,
      durationMs,
      requestBody: body,
      responseData,
    });

    if (!ok) {
      const errMsg =
        (responseData && (responseData.error || responseData.detail)) ||
        (typeof responseData === "object" && responseData ? JSON.stringify(responseData) : `HTTP ${statusCode}`);
      const error = new Error(errMsg);
      error.status = statusCode;
      error.data = responseData;
      throw error;
    }

    return responseData;
  }

  function pushApiLog(entry) {
    state.apiLogs.unshift(entry);
    if (state.apiLogs.length > 80) state.apiLogs.pop();
    document.getElementById("api-log-count").textContent = String(state.apiLogs.length);
    renderApiLogs();
  }

  function renderApiLogs() {
    const listEl = document.getElementById("api-log-list");
    const filtered = state.apiLogs.filter(
      (item) => state.logFilter === "all" || item.service === state.logFilter
    );

    if (!filtered.length) {
      listEl.innerHTML = `<div class="empty-state-sm">Chưa có request API nào khớp bộ lọc.</div>`;
      return;
    }

    listEl.innerHTML = filtered
      .map((item) => {
        const statusClass =
          item.statusCode >= 200 && item.statusCode < 300
            ? "status-2xx"
            : item.statusCode >= 400 && item.statusCode < 500
              ? "status-4xx"
              : "status-5xx";
        const methodClass = `method-${item.method.toLowerCase()}`;
        return `
          <details class="log-entry">
            <summary class="log-summary">
              <span class="method-badge ${methodClass}">${escapeHtml(item.method)}</span>
              <span class="status-pill ${statusClass}">${item.statusCode || "ERR"}</span>
              <span class="log-url">${escapeHtml(item.url)}</span>
              ${item.stepLabel ? `<span class="log-step">[${escapeHtml(item.stepLabel)}]</span>` : ""}
              <span class="log-time">${item.timestamp} &bull; ${item.durationMs}ms</span>
            </summary>
            <div class="log-payload">
              <div>
                <h4>Request Payload</h4>
                <pre>${escapeHtml(item.requestBody !== null ? JSON.stringify(item.requestBody, null, 2) : "(Không có body)")}</pre>
              </div>
              <div>
                <h4>Response Body</h4>
                <pre>${escapeHtml(JSON.stringify(item.responseData, null, 2))}</pre>
              </div>
            </div>
          </details>
        `;
      })
      .join("");
  }

  // ---------- Health Check & Swagger Links ----------
  function syncSwaggerLinks() {
    const pSwagger = `${state.config.productUrl}/swagger/`;
    const oSwagger = `${state.config.orderUrl}/swagger/`;
    const rSwagger = `${state.config.reportUrl}/swagger/`;

    document.getElementById("pill-product").href = pSwagger;
    document.getElementById("pill-order").href = oSwagger;
    document.getElementById("pill-report").href = rSwagger;
    document.getElementById("lnk-swagger-product").href = pSwagger;
    document.getElementById("lnk-swagger-order").href = oSwagger;
    document.getElementById("lnk-swagger-report").href = rSwagger;
  }

  async function checkServiceHealth(pillId, baseUrl) {
    const pill = document.getElementById(pillId);
    try {
      const resp = await fetch(`${baseUrl}/`, { method: "GET" });
      if (resp.ok) {
        pill.className = "svc-pill svc-online";
      } else {
        pill.className = "svc-pill svc-offline";
      }
    } catch (_) {
      pill.className = "svc-pill svc-offline";
    }
  }

  async function checkAllHealth() {
    await Promise.all([
      checkServiceHealth("pill-product", state.config.productUrl),
      checkServiceHealth("pill-order", state.config.orderUrl),
      checkServiceHealth("pill-report", state.config.reportUrl),
    ]);
  }

  // ---------- Tab Navigation ----------
  function switchTab(tabName) {
    state.activeTab = tabName;
    document.querySelectorAll(".nav-tab").forEach((btn) => {
      const active = btn.dataset.tab === tabName;
      btn.classList.toggle("is-active", active);
      if (active) btn.setAttribute("aria-current", "page");
      else btn.removeAttribute("aria-current");
    });

    document.querySelectorAll(".tab-panel").forEach((panel) => {
      panel.classList.toggle("is-active", panel.id === `tab-${tabName}`);
    });

    if (tabName === "shop") {
      loadProducts();
    } else if (tabName === "orders") {
      loadOrdersAndReports();
    } else if (tabName === "reports") {
      loadReportsDashboard();
    }
  }

  // ---------- TAB 1: Product Catalog & Cart ----------
  async function loadProducts() {
    const grid = document.getElementById("product-grid");
    try {
      const data = await apiCall("GET", `${state.config.productUrl}/products`, null, "Bước 1: Lấy danh sách sản phẩm");
      state.products = Array.isArray(data) ? data : data.results || [];
      renderProducts();
    } catch (err) {
      grid.innerHTML = `<div class="empty-state">Không thể kết nối Product Service (${escapeHtml(state.config.productUrl)}): ${escapeHtml(err.message)}</div>`;
      showToast("Lỗi tải danh sách sản phẩm từ cổng 8001", "error");
    }
  }

  function renderProducts() {
    const grid = document.getElementById("product-grid");
    const keyword = (document.getElementById("product-search").value || "").trim().toLowerCase();
    const stockFilter = document.getElementById("product-stock-filter").value;

    const filtered = state.products.filter((p) => {
      if (p.is_active === false) return false;
      const matchesText =
        !keyword ||
        (p.name || "").toLowerCase().includes(keyword) ||
        (p.sku || "").toLowerCase().includes(keyword);
      if (!matchesText) return false;

      const stock = Number(p.stock_quantity || 0);
      if (stockFilter === "in_stock") return stock > 0;
      if (stockFilter === "low_stock") return stock > 0 && stock <= 5;
      return true;
    });

    if (!filtered.length) {
      grid.innerHTML = `<div class="empty-state">Không tìm thấy sản phẩm phù hợp.</div>`;
      return;
    }

    grid.innerHTML = filtered
      .map((p) => {
        const stock = Number(p.stock_quantity || 0);
        const stockClass = stock === 0 ? "stock-out" : stock <= 5 ? "stock-low" : "stock-ok";
        const stockLabel = stock === 0 ? "Hết hàng" : `Tồn kho: ${stock}`;
        const disabledAttr = stock <= 0 ? "disabled" : "";

        return `
          <article class="product-card ${stock === 0 ? "is-out" : ""}" data-product-id="${p.id}">
            <div class="product-top">
              <span class="sku-badge">#${p.id} &bull; ${escapeHtml(p.sku)}</span>
              <span class="stock-badge ${stockClass}">${stockLabel}</span>
            </div>
            <h3 class="product-name">${escapeHtml(p.name)}</h3>
            <p class="product-desc">${escapeHtml(p.description || "Sản phẩm công nghệ chính hãng.")}</p>
            <div class="product-pricing">
              <span class="price-sell">${formatVND(p.price)}</span>
              <span class="price-cost" title="Giá vốn dùng để tính lợi nhuận báo cáo">Vốn: ${formatVND(p.cost_price)}</span>
            </div>
            <div class="product-buy-row">
              <div class="qty-stepper">
                <button type="button" class="qty-dec" data-pid="${p.id}" ${disabledAttr} aria-label="Giảm số lượng">&minus;</button>
                <input type="number" class="qty-input" id="qty-input-${p.id}" value="1" min="1" max="${Math.max(1, stock)}" ${disabledAttr} aria-label="Số lượng mua" />
                <button type="button" class="qty-inc" data-pid="${p.id}" ${disabledAttr} aria-label="Tăng số lượng">+</button>
              </div>
              <button type="button" class="btn btn-primary btn-sm btn-add-cart" style="flex:1" data-pid="${p.id}" ${disabledAttr}>
                ${stock === 0 ? "Hết hàng" : "Thêm vào giỏ"}
              </button>
            </div>
          </article>
        `;
      })
      .join("");
  }

  function addToCart(productId, quantity) {
    const product = state.products.find((p) => p.id === productId);
    if (!product) return;

    const maxStock = Number(product.stock_quantity || 0);
    if (maxStock <= 0) {
      showToast("Sản phẩm đã hết hàng.", "warning");
      return;
    }

    const existing = state.cart.find((c) => c.product_id === productId);
    const desiredQty = (existing ? existing.quantity : 0) + quantity;
    if (desiredQty > maxStock) {
      showToast(`Số lượng vượt quá tồn kho hiện tại (${maxStock} sản phẩm).`, "warning");
      return;
    }

    if (existing) {
      existing.quantity = desiredQty;
      existing.stock_quantity = maxStock;
    } else {
      state.cart.push({
        product_id: product.id,
        sku: product.sku,
        name: product.name,
        unit_price: Number(product.price),
        unit_cost: Number(product.cost_price || 0),
        quantity,
        stock_quantity: maxStock,
      });
    }

    renderCart();
    showToast(`Đã thêm "${product.name}" x ${quantity} vào giỏ hàng.`, "success");
  }

  function updateCartQty(productId, delta) {
    const idx = state.cart.findIndex((c) => c.product_id === productId);
    if (idx === -1) return;
    const item = state.cart[idx];
    const prod = state.products.find((p) => p.id === productId);
    const maxStock = prod ? Number(prod.stock_quantity) : item.stock_quantity;

    const nextQty = item.quantity + delta;
    if (nextQty <= 0) {
      state.cart.splice(idx, 1);
    } else if (nextQty > maxStock) {
      showToast(`Chỉ còn ${maxStock} sản phẩm trong kho.`, "warning");
      return;
    } else {
      item.quantity = nextQty;
      item.stock_quantity = maxStock;
    }
    renderCart();
  }

  function renderCart() {
    const listEl = document.getElementById("cart-items");
    const totalQty = state.cart.reduce((sum, item) => sum + item.quantity, 0);
    const totalRevenue = state.cart.reduce((sum, item) => sum + item.unit_price * item.quantity, 0);
    const totalCost = state.cart.reduce((sum, item) => sum + item.unit_cost * item.quantity, 0);
    const totalProfit = totalRevenue - totalCost;

    document.getElementById("nav-cart-count").textContent = String(totalQty);
    document.getElementById("cart-total-qty").textContent = String(totalQty);
    document.getElementById("cart-total-cost").textContent = formatVND(totalCost);
    document.getElementById("cart-total-profit").textContent = formatVND(totalProfit);
    document.getElementById("cart-total-amount").textContent = formatVND(totalRevenue);

    if (!state.cart.length) {
      listEl.innerHTML = `<div class="cart-empty">Chưa có sản phẩm nào trong giỏ hàng. Hãy chọn sản phẩm bên trái.</div>`;
      return;
    }

    listEl.innerHTML = state.cart
      .map(
        (item) => `
        <div class="cart-item">
          <div class="cart-item-info">
            <div class="cart-item-name">${escapeHtml(item.name)}</div>
            <div class="cart-item-meta">
              ${formatVND(item.unit_price)} &times; ${item.quantity} = <strong>${formatVND(item.unit_price * item.quantity)}</strong>
            </div>
          </div>
          <div class="cart-item-actions">
            <button type="button" class="cart-qty-btn" data-cart-dec="${item.product_id}" aria-label="Giảm">&minus;</button>
            <span class="mono">${item.quantity}</span>
            <button type="button" class="cart-qty-btn" data-cart-inc="${item.product_id}" aria-label="Tăng">+</button>
            <button type="button" class="cart-remove-btn" data-cart-rm="${item.product_id}" title="Xóa khỏi giỏ" aria-label="Xóa">&times;</button>
          </div>
        </div>
      `
      )
      .join("");
  }

  function renderCheckoutProgress(steps) {
    const box = document.getElementById("checkout-progress");
    box.classList.remove("hidden");
    box.innerHTML = steps
      .map(
        (s) => `
        <div class="prog-step is-${s.status}">
          <span class="prog-dot"></span>
          <span>${escapeHtml(s.label)}</span>
        </div>
      `
      )
      .join("");
  }

  async function handleCheckoutSubmit(event) {
    event.preventDefault();
    if (!state.cart.length) {
      showToast("Giỏ hàng đang trống. Vui lòng chọn ít nhất 1 sản phẩm.", "warning");
      return;
    }

    const customerName = document.getElementById("customer-name").value.trim();
    const customerEmail = document.getElementById("customer-email").value.trim();
    const customerPhone = document.getElementById("customer-phone").value.trim();
    const shippingAddress = document.getElementById("shipping-address").value.trim();
    const notes = document.getElementById("customer-notes").value.trim();

    if (!customerName || !customerEmail) {
      showToast("Vui lòng nhập Tên khách hàng và Email hợp lệ.", "warning");
      return;
    }

    const submitBtn = document.getElementById("btn-submit-order");
    const successBox = document.getElementById("checkout-success-box");
    successBox.classList.add("hidden");
    submitBtn.disabled = true;

    const demoMode = document.getElementById("checkout-demo-mode").checked;
    const cart = state.cart.map((item) => ({ ...item }));
    const customer = {
      customer_name: customerName,
      customer_email: customerEmail,
      customer_phone: customerPhone,
      shipping_address: shippingAddress,
      notes,
    };
    const progress = demoMode ? [
      { label: "1. POST :8002/orders — Tạo đơn hàng", status: "running" },
      { label: "2. POST :8002/order_items — Thêm sản phẩm vào đơn", status: "pending" },
      { label: `3. PUT :8001/products/:id — Cập nhật tồn kho (${cart.length} SP)`, status: "pending" },
    ] : [
      { label: "POST :8002/api/orders/ — Tạo đơn và cập nhật tồn kho", status: "running" },
    ];
    renderCheckoutProgress(progress);

    try {
      const createdOrder = demoMode
        ? await createDemoOrder(customer, cart, progress)
        : await apiCall(
          "POST",
          `${state.config.orderUrl}/api/orders/`,
          {
            ...customer,
            items: cart.map(({ product_id, quantity }) => ({ product_id, quantity })),
          },
          "Tạo đơn và cập nhật tồn kho qua Order Service"
        );
      progress[progress.length - 1].status = "done";
      renderCheckoutProgress(progress);

      // Reset giỏ hàng & tải lại tồn kho mới nhất
      state.cart = [];
      renderCart();
      await Promise.all([loadProducts(), loadOrdersAndReports(true)]);

      successBox.innerHTML = `
        <div>
          <strong>Đặt hàng thành công!</strong> Mã đơn: <code class="mono">${escapeHtml(createdOrder.order_code)}</code>
          (ID: #${createdOrder.id}) &bull; Tổng tiền: <strong>${formatVND(createdOrder.total_amount)}</strong>
        </div>
        <div>
          <button type="button" class="btn btn-success btn-sm" id="btn-go-orders-after-checkout">
            Chuyển sang Bước 3: Thanh toán, Vận chuyển &amp; Lập báo cáo &rarr;
          </button>
        </div>
      `;
      successBox.classList.remove("hidden");
      document.getElementById("btn-go-orders-after-checkout").addEventListener("click", () => {
        switchTab("orders");
      });
      showToast(`Đã tạo đơn ${createdOrder.order_code} và cập nhật tồn kho thành công!`, "success");
    } catch (err) {
      const running = progress.find((s) => s.status === "running");
      if (running) running.status = "error";
      renderCheckoutProgress(progress);
      showToast(`Đặt hàng thất bại: ${err.message}`, "error");
    } finally {
      submitBtn.disabled = false;
    }
  }

  async function createDemoOrder(customer, cart, progress) {
    const order = await apiCall("POST", `${state.config.orderUrl}/orders`, customer, "Bước 2.1: Tạo đơn hàng mới");
    progress[0].status = "done";
    progress[1].status = "running";
    renderCheckoutProgress(progress);

    const result = await apiCall(
      "POST",
      `${state.config.orderUrl}/order_items`,
      {
        order_id: order.id,
        items: cart.map(({ product_id, quantity, unit_price, unit_cost, name }) => ({
          product_id, quantity, unit_price, unit_cost, product_name: name,
        })),
      },
      "Bước 2.2: Thêm sản phẩm vào đơn hàng"
    );
    progress[1].status = "done";
    progress[2].status = "running";
    renderCheckoutProgress(progress);

    for (const item of cart) {
      const product = state.products.find((p) => p.id === item.product_id);
      const currentStock = product ? Number(product.stock_quantity) : item.stock_quantity;
      const newStock = Math.max(0, currentStock - item.quantity);
      await apiCall(
        "PUT",
        `${state.config.productUrl}/products/${item.product_id}`,
        { stock_quantity: newStock },
        `Bước 2.3: Cập nhật tồn kho SP #${item.product_id} (${currentStock} → ${newStock})`
      );
    }
    return { ...order, total_amount: result.order_total };
  }

  // ---------- TAB 2: Orders, Payment/Shipping & Report Creation ----------
  async function loadOrdersAndReports(silent = false) {
    const container = document.getElementById("orders-list");
    try {
      const [ordersData, reportsData] = await Promise.all([
        apiCall("GET", `${state.config.orderUrl}/orders`, null, "Tải danh sách đơn hàng"),
        apiCall("GET", `${state.config.reportUrl}/reports/orders`, null, "Đối chiếu báo cáo đơn hàng").catch(() => ({
          reports: [],
        })),
      ]);

      state.orders = Array.isArray(ordersData) ? ordersData : ordersData.results || [];
      state.orderReports = (reportsData && reportsData.reports) || [];

      const pendingActionCount = state.orders.filter((o) => {
        const isReported = state.orderReports.some((r) => r.order_id === o.id);
        return o.status !== "CANCELLED" && (o.status !== "COMPLETED" || !isReported);
      }).length;
      document.getElementById("nav-pending-count").textContent = String(pendingActionCount);

      if (!silent || state.activeTab === "orders") {
        renderOrders();
      }
    } catch (err) {
      if (!silent) {
        container.innerHTML = `<div class="empty-state">Không thể tải đơn hàng từ Order Service (:8002): ${escapeHtml(err.message)}</div>`;
        showToast("Lỗi tải danh sách đơn hàng", "error");
      }
    }
  }

  function getOrderFinancials(order) {
    const productMap = new Map(state.products.map((p) => [p.id, p]));
    let totalSold = 0;
    let totalRevenue = 0;
    let totalCost = 0;
    const reportItems = (order.items || []).map((it) => {
      const qty = Number(it.quantity || 0);
      const unitPrice = Number(it.unit_price || 0);
      const fallbackCost = productMap.has(it.product_id) ? Number(productMap.get(it.product_id).cost_price || 0) : 0;
      const unitCost = Number(it.unit_cost || 0) > 0 ? Number(it.unit_cost) : fallbackCost;
      const revenue = Number(it.subtotal || unitPrice * qty);
      const cost = unitCost * qty;

      totalSold += qty;
      totalRevenue += revenue;
      totalCost += cost;

      return {
        product_id: it.product_id,
        product_name: it.product_name,
        sku: productMap.has(it.product_id) ? productMap.get(it.product_id).sku : "",
        total_sold: qty,
        revenue,
        cost,
      };
    });

    return {
      totalSold,
      totalRevenue,
      totalCost,
      totalProfit: totalRevenue - totalCost,
      reportItems,
    };
  }

  function statusBadgeHtml(status, display) {
    const st = (status || "").toUpperCase();
    let cls = "badge-info";
    if (st === "PENDING") cls = "badge-pending";
    else if (st === "COMPLETED" || st === "DELIVERED") cls = "badge-completed";
    else if (st === "CANCELLED") cls = "badge-cancelled";
    return `<span class="badge ${cls}">${escapeHtml(display || st)} (${escapeHtml(st)})</span>`;
  }

  function renderOrders() {
    const container = document.getElementById("orders-list");
    const statusFilter = document.getElementById("order-status-filter").value;
    const keyword = (document.getElementById("order-search").value || "").trim().toLowerCase();

    const reportedMap = new Map(state.orderReports.filter((r) => r.order_id).map((r) => [r.order_id, r]));

    const filtered = state.orders.filter((o) => {
      if (statusFilter !== "all" && o.status !== statusFilter) return false;
      if (keyword) {
        const hay = `${o.order_code} ${o.customer_name} ${o.customer_email} ${o.id}`.toLowerCase();
        if (!hay.includes(keyword)) return false;
      }
      return true;
    });

    if (!filtered.length) {
      container.innerHTML = `<div class="empty-state">Chưa có đơn hàng nào khớp bộ lọc. Hãy tạo đơn hàng ở tab Cửa hàng!</div>`;
      return;
    }

    container.innerHTML = filtered
      .map((o) => {
        const existingReport = reportedMap.get(o.id);
        const isCompleted = o.status === "COMPLETED";
        const isCancelled = o.status === "CANCELLED";
        const fin = getOrderFinancials(o);

        const step2Class = isCompleted ? "done" : isCancelled ? "" : "current";
        const step3Class = existingReport ? "done" : isCompleted ? "current" : "";

        const itemsRows = (o.items || []).length
          ? o.items
              .map(
                (it) => `
              <tr>
                <td><span class="mono">#${it.product_id}</span> ${escapeHtml(it.product_name)}</td>
                <td class="num">${it.quantity}</td>
                <td class="num">${formatVND(it.unit_price)}</td>
                <td class="num">${formatVND(it.unit_cost)}</td>
                <td class="num"><strong>${formatVND(it.subtotal)}</strong></td>
              </tr>`
              )
              .join("")
          : `<tr><td colspan="5" style="text-align:center;color:#64748B;">Đơn hàng chưa có sản phẩm.</td></tr>`;

        return `
          <article class="order-card" data-order-id="${o.id}">
            <div class="order-card-head">
              <div class="order-id-block">
                <span class="order-code">${escapeHtml(o.order_code)}</span>
                <span class="chip-code">ID #${o.id}</span>
                ${statusBadgeHtml(o.status, o.status_display)}
                ${
                  existingReport
                    ? `<span class="badge badge-reported">Đã lập báo cáo (${escapeHtml(existingReport.report_code)})</span>`
                    : ""
                }
              </div>
              <div class="mono" style="font-size:12px;color:#475569;">${formatDateTime(o.created_at)}</div>
            </div>

            <div class="order-card-body">
              <div class="order-meta-grid">
                <div>
                  <div class="meta-label">Khách hàng</div>
                  <div class="meta-value">${escapeHtml(o.customer_name)}</div>
                </div>
                <div>
                  <div class="meta-label">Email</div>
                  <div class="meta-value mono" style="font-size:12.5px;">${escapeHtml(o.customer_email)}</div>
                </div>
                <div>
                  <div class="meta-label">Thanh toán / Vận chuyển</div>
                  <div class="meta-value">${escapeHtml(o.payment_status_display || o.payment_status || "—")} &bull; ${escapeHtml(o.shipping_status_display || o.shipping_status || "—")}</div>
                </div>
                <div>
                  <div class="meta-label">Doanh thu / Lợi nhuận dự kiến</div>
                  <div class="meta-value mono">
                    <span class="text-primary">${formatVND(fin.totalRevenue)}</span>
                    <span class="text-success" style="font-size:12px;">(+${formatVND(fin.totalProfit)})</span>
                  </div>
                </div>
              </div>

              <div class="order-pipeline">
                <div class="pipe-step done">
                  <span>1. Tạo đơn &amp; Trừ kho</span>
                </div>
                <div class="pipe-step ${step2Class}">
                  <span>2. Thanh toán &amp; Vận chuyển (${isCompleted ? "COMPLETED" : "PUT /orders/:id"})</span>
                </div>
                <div class="pipe-step ${step3Class}">
                  <span>3. Báo cáo Đơn &amp; Sản phẩm (${existingReport ? "Đã lưu" : "POST /reports/..."})</span>
                </div>
              </div>

              <div class="table-responsive">
                <table class="order-items-mini">
                  <thead>
                    <tr>
                      <th>Sản phẩm</th>
                      <th class="num">SL</th>
                      <th class="num">Đơn giá bán</th>
                      <th class="num">Giá gốc (Cost)</th>
                      <th class="num">Thành tiền</th>
                    </tr>
                  </thead>
                  <tbody>${itemsRows}</tbody>
                </table>
              </div>
            </div>

            <div class="order-card-foot">
              <div class="card-sub">
                ${o.notes ? `Ghi chú: ${escapeHtml(o.notes)}` : "Sẵn sàng thực hiện các bước tiếp theo trong quy trình SOA."}
              </div>
              <div class="order-actions">
                <button type="button" class="btn btn-outline btn-sm" data-action="view-order" data-id="${o.id}">
                  Chi tiết đơn
                </button>
                ${
                  !isCompleted && !isCancelled
                    ? `
                  <button type="button" class="btn btn-secondary btn-sm" data-action="open-fulfill" data-id="${o.id}">
                    Thanh toán &amp; Vận chuyển
                  </button>
                  <button type="button" class="btn btn-accent btn-sm" data-action="quick-complete-report" data-id="${o.id}">
                    Hoàn tất &amp; Lập báo cáo nhanh
                  </button>`
                    : ""
                }
                ${
                  isCompleted && !existingReport && (o.items || []).length > 0
                    ? `
                  <button type="button" class="btn btn-success btn-sm" data-action="create-reports" data-id="${o.id}">
                    Tạo báo cáo Đơn &amp; Sản phẩm
                  </button>`
                    : ""
                }
                ${
                  existingReport
                    ? `
                  <button type="button" class="btn btn-primary btn-sm" data-action="view-order-report" data-report-id="${existingReport.id}">
                    Xem báo cáo (${escapeHtml(existingReport.report_code)})
                  </button>`
                    : ""
                }
              </div>
            </div>
          </article>
        `;
      })
      .join("");
  }

  function openFulfillModal(orderId) {
    const order = state.orders.find((o) => o.id === orderId);
    if (!order) return;
    state.fulfillTargetOrderId = orderId;
    document.getElementById("fulfill-order-summary").textContent =
      `Đơn hàng ${order.order_code} (#${order.id}) — Khách hàng: ${order.customer_name} — Tổng tiền: ${formatVND(order.total_amount)}`;
    document.getElementById("fulfill-api-preview").textContent = `${state.config.orderUrl}/orders/${order.id}`;
    openModal("modal-fulfill");
  }

  async function completeOrderPaymentAndShipping(orderId, customNote = "") {
    const order = state.orders.find((o) => o.id === orderId);
    const payload = { status: "completed" };
    if (customNote) {
      payload.notes = order && order.notes ? `${order.notes} | ${customNote}` : customNote;
    }
    return apiCall(
      "PUT",
      `${state.config.orderUrl}/orders/${orderId}`,
      payload,
      `Bước 3: Cập nhật trạng thái đơn #${orderId} → completed`
    );
  }

  async function generateReportsForOrder(order) {
    if (!state.products.length) {
      await loadProducts().catch(() => {});
    }
    const fin = getOrderFinancials(order);
    if (!fin.reportItems.length) {
      throw new Error("Đơn hàng không có sản phẩm nào để lập báo cáo.");
    }

    // Bước 4.1: POST localhost:8003/reports/orders
    const orderReport = await apiCall(
      "POST",
      `${state.config.reportUrl}/reports/orders`,
      { order_id: order.id },
      `Bước 4.1: Tạo báo cáo đơn hàng #${order.id}`
    );

    // Bước 4.2: POST localhost:8003/reports/products
    const productReport = await apiCall(
      "POST",
      `${state.config.reportUrl}/reports/products`,
      { order_id: order.id },
      `Bước 4.2: Cập nhật báo cáo ${fin.reportItems.length} sản phẩm`
    );

    return { orderReport, productReport };
  }

  // ---------- TAB 3: Sales Analytics & Reports ----------
  async function loadReportsDashboard() {
    try {
      const [ordResp, prodResp] = await Promise.all([
        apiCall("GET", `${state.config.reportUrl}/reports/orders`, null, "Bước 5: Lấy thống kê báo cáo đơn hàng"),
        apiCall("GET", `${state.config.reportUrl}/reports/products`, null, "Bước 5: Lấy thống kê báo cáo sản phẩm"),
      ]);

      state.orderReports = ordResp.reports || [];
      state.orderReportsSummary = ordResp.summary || {};
      state.productReports = prodResp.reports || [];
      state.productReportsSummary = prodResp.summary || {};

      renderReportsDashboard();
    } catch (err) {
      showToast(`Không thể tải báo cáo từ Report Service (:8003): ${err.message}`, "error");
    }
  }

  function renderReportsDashboard() {
    // Ưu tiên số liệu tổng hợp từ báo cáo sản phẩm (hoặc đơn hàng nếu có)
    const prodSum = state.productReportsSummary || {};
    const ordSum = state.orderReportsSummary || {};
    const revenue = Number(ordSum.total_revenue || prodSum.total_revenue || 0);
    const cost = Number(ordSum.total_cost || prodSum.total_cost || 0);
    const profit = revenue - cost;
    const margin = revenue > 0 ? ((profit / revenue) * 100).toFixed(2) : "0.00";
    const totalSold = Number(ordSum.total_sold || prodSum.total_sold || 0);

    document.getElementById("kpi-revenue").textContent = formatVND(revenue);
    document.getElementById("kpi-cost").textContent = formatVND(cost);
    document.getElementById("kpi-profit").textContent = formatVND(profit);
    document.getElementById("kpi-margin").textContent = `Biên lợi nhuận: ${margin}%`;
    document.getElementById("kpi-sold").textContent = String(totalSold);
    document.getElementById("kpi-orders-meta").textContent = `${state.orderReports.length} đơn hàng đã báo cáo`;
    document.getElementById("kpi-products-meta").textContent = `${state.productReports.length} sản phẩm có doanh số`;

    document.getElementById("product-report-count").textContent = `${state.productReports.length} sản phẩm`;
    document.getElementById("order-report-count").textContent = `${state.orderReports.length} báo cáo`;

    // Product reports table
    const prodTbody = document.getElementById("product-reports-tbody");
    if (!state.productReports.length) {
      prodTbody.innerHTML = `<tr><td colspan="9" class="table-empty">Chưa có báo cáo sản phẩm. Hãy hoàn tất 1 đơn hàng và bấm "Tạo báo cáo" ở tab Đơn hàng.</td></tr>`;
    } else {
      prodTbody.innerHTML = state.productReports
        .map(
          (r) => `
          <tr>
            <td class="mono">#${r.product_id}</td>
            <td>
              <strong>${escapeHtml(r.product_name || `Sản phẩm #${r.product_id}`)}</strong>
              ${r.sku ? `<div class="mono" style="font-size:11px;color:#64748B;">${escapeHtml(r.sku)}</div>` : ""}
            </td>
            <td class="num">${r.current_stock !== null && r.current_stock !== undefined ? r.current_stock : "—"}</td>
            <td class="num"><strong>${r.total_sold}</strong></td>
            <td class="num text-primary">${formatVND(r.revenue)}</td>
            <td class="num">${formatVND(r.cost)}</td>
            <td class="num text-success"><strong>${formatVND(r.profit)}</strong></td>
            <td class="num">${Number(r.profit_margin_percent || 0).toFixed(1)}%</td>
            <td class="actions-col">
              <button type="button" class="btn btn-outline btn-xs" data-inspect-product-report="${r.product_id}">
                Chi tiết /:id
              </button>
            </td>
          </tr>
        `
        )
        .join("");
    }

    // Order reports table
    const ordTbody = document.getElementById("order-reports-tbody");
    if (!state.orderReports.length) {
      ordTbody.innerHTML = `<tr><td colspan="9" class="table-empty">Chưa có báo cáo đơn hàng nào được tạo.</td></tr>`;
    } else {
      ordTbody.innerHTML = state.orderReports
        .map(
          (r) => `
          <tr>
            <td class="mono">#${r.id}</td>
            <td>
              <strong class="mono">${escapeHtml(r.report_code)}</strong>
              ${r.order_code ? `<div class="mono" style="font-size:11px;color:#64748B;">${escapeHtml(r.order_code)} (Order #${r.order_id})</div>` : ""}
            </td>
            <td>
              ${escapeHtml(r.customer_name || "Khách lẻ")}
              ${r.customer_email ? `<div style="font-size:11.5px;color:#64748B;">${escapeHtml(r.customer_email)}</div>` : ""}
            </td>
            <td class="num"><strong>${r.total_sold}</strong></td>
            <td class="num text-primary">${formatVND(r.revenue)}</td>
            <td class="num">${formatVND(r.cost)}</td>
            <td class="num text-success"><strong>${formatVND(r.profit)}</strong></td>
            <td class="mono" style="font-size:12px;">${formatDateTime(r.created_at)}</td>
            <td class="actions-col">
              <button type="button" class="btn btn-outline btn-xs" data-inspect-order-report="${r.id}">
                Chi tiết /:id
              </button>
            </td>
          </tr>
        `
        )
        .join("");
    }

    renderCharts();
  }

  function renderCharts() {
    if (typeof window.Chart === "undefined") return;

    const labels = state.productReports.map((r) => {
      const name = r.product_name || `SP #${r.product_id}`;
      return name.length > 22 ? name.slice(0, 22) + "…" : name;
    });
    const revenues = state.productReports.map((r) => Number(r.revenue || 0));
    const costs = state.productReports.map((r) => Number(r.cost || 0));
    const profits = state.productReports.map((r) => Number(r.profit || 0));

    if (state.charts.finance) state.charts.finance.destroy();
    if (state.charts.share) state.charts.share.destroy();

    const ctx1 = document.getElementById("chart-product-finance").getContext("2d");
    state.charts.finance = new window.Chart(ctx1, {
      type: "bar",
      data: {
        labels: labels.length ? labels : ["Chưa có dữ liệu"],
        datasets: [
          { label: "Doanh thu", data: revenues.length ? revenues : [0], backgroundColor: "#1E40AF", borderRadius: 4 },
          { label: "Chi phí vốn", data: costs.length ? costs : [0], backgroundColor: "#94A3B8", borderRadius: 4 },
          { label: "Lợi nhuận", data: profits.length ? profits : [0], backgroundColor: "#059669", borderRadius: 4 },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { position: "bottom" },
        },
        scales: {
          y: {
            beginAtZero: true,
            ticks: {
              callback: (v) => (v >= 1e6 ? `${(v / 1e6).toFixed(0)}tr` : v),
            },
          },
        },
      },
    });

    const ctx2 = document.getElementById("chart-revenue-share").getContext("2d");
    state.charts.share = new window.Chart(ctx2, {
      type: "doughnut",
      data: {
        labels: labels.length ? labels : ["Chưa có dữ liệu"],
        datasets: [
          {
            data: revenues.length ? revenues : [1],
            backgroundColor: revenues.length
              ? ["#1E40AF", "#3B82F6", "#D97706", "#059669", "#7C3AED", "#0EA5E9"]
              : ["#E2E8F0"],
            borderWidth: 2,
            borderColor: "#FFFFFF",
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { position: "bottom" },
        },
      },
    });
  }

  // ---------- Detail Inspection (GET /:id) ----------
  async function inspectOrderDetail(orderId) {
    const url = `${state.config.orderUrl}/orders/${orderId}`;
    try {
      const data = await apiCall("GET", url, null, `Xem chi tiết đơn hàng #${orderId}`);
      showDetailModal(`Chi tiết Đơn hàng ${data.order_code}`, `GET ${url}`, data, [
        ["Mã đơn hàng", data.order_code],
        ["Trạng thái", `${data.status_display} (${data.status})`],
        ["Khách hàng", `${data.customer_name} (${data.customer_email})`],
        ["Tổng tiền", formatVND(data.total_amount)],
      ]);
    } catch (err) {
      showToast(`Lỗi xem đơn hàng #${orderId}: ${err.message}`, "error");
    }
  }

  async function inspectOrderReportById(reportId) {
    const url = `${state.config.reportUrl}/reports/orders/${reportId}`;
    try {
      const data = await apiCall("GET", url, null, `Bước 5: Tra cứu báo cáo đơn #${reportId}`);
      showDetailModal(`Báo cáo Đơn hàng ${data.report_code}`, `GET ${url}`, data, [
        ["Mã báo cáo", data.report_code],
        ["Đơn hàng", `${data.order_code || "—"} (Order ID: #${data.order_id ?? "—"})`],
        ["Tổng SL bán", String(data.total_sold)],
        ["Doanh thu", formatVND(data.revenue)],
        ["Chi phí vốn", formatVND(data.cost)],
        ["Lợi nhuận", `${formatVND(data.profit)} (${data.profit_margin_percent}%)`],
      ]);
    } catch (err) {
      showToast(`Không tìm thấy báo cáo đơn hàng #${reportId}: ${err.message}`, "error");
    }
  }

  async function inspectProductReportById(productId) {
    const url = `${state.config.reportUrl}/reports/products/${productId}`;
    try {
      const data = await apiCall("GET", url, null, `Bước 5: Tra cứu báo cáo sản phẩm #${productId}`);
      showDetailModal(
        `Báo cáo Sản phẩm #${data.product_id} — ${data.product_name}`,
        `GET ${url}`,
        data,
        [
          ["Sản phẩm", `${data.product_name} (${data.sku || "N/A"})`],
          ["Tồn kho hiện tại", data.current_stock !== null && data.current_stock !== undefined ? String(data.current_stock) : "—"],
          ["Tổng đã bán", `${data.total_sold} (${data.orders_count} lượt đơn)`],
          ["Doanh thu", formatVND(data.revenue)],
          ["Chi phí vốn", formatVND(data.cost)],
          ["Lợi nhuận", `${formatVND(data.profit)} (${data.profit_margin_percent}%)`],
        ]
      );
    } catch (err) {
      showToast(`Không tìm thấy báo cáo sản phẩm #${productId}: ${err.message}`, "error");
    }
  }

  function showDetailModal(title, endpointText, rawJson, keyValueRows) {
    document.getElementById("modal-detail-title").textContent = title;
    document.getElementById("modal-detail-endpoint").textContent = endpointText;
    const bodyEl = document.getElementById("modal-detail-body");

    const kvHtml = keyValueRows
      .map(
        ([k, v]) => `
        <div>
          <div class="meta-label">${escapeHtml(k)}</div>
          <div class="meta-value">${escapeHtml(v)}</div>
        </div>
      `
      )
      .join("");

    bodyEl.innerHTML = `
      <div class="order-meta-grid">${kvHtml}</div>
      <div>
        <div class="meta-label" style="margin-bottom:6px;">Dữ liệu JSON trả về từ Service</div>
        <pre class="json-viewer">${escapeHtml(JSON.stringify(rawJson, null, 2))}</pre>
      </div>
    `;
    openModal("modal-detail");
  }

  // ---------- Modal Helpers ----------
  function openModal(id) {
    document.getElementById(id).classList.remove("hidden");
  }

  function closeModal(id) {
    document.getElementById(id).classList.add("hidden");
  }

  // ---------- Event Bindings ----------
  function bindEvents() {
    // Navigation tabs & workflow strip jumps
    document.querySelectorAll(".nav-tab").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.dataset.tab));
    });
    document.querySelectorAll(".wf-chip").forEach((chip) => {
      chip.addEventListener("click", () => switchTab(chip.dataset.jump));
    });

    // Product search / filter / refresh
    document.getElementById("product-search").addEventListener("input", renderProducts);
    document.getElementById("product-stock-filter").addEventListener("change", renderProducts);
    document.getElementById("btn-refresh-products").addEventListener("click", loadProducts);

    // Product grid delegation
    document.getElementById("product-grid").addEventListener("click", (e) => {
      const decBtn = e.target.closest(".qty-dec");
      if (decBtn) {
        const input = document.getElementById(`qty-input-${decBtn.dataset.pid}`);
        input.value = String(Math.max(1, Number(input.value || 1) - 1));
        return;
      }
      const incBtn = e.target.closest(".qty-inc");
      if (incBtn) {
        const input = document.getElementById(`qty-input-${incBtn.dataset.pid}`);
        const max = Number(input.max || 99);
        input.value = String(Math.min(max, Number(input.value || 1) + 1));
        return;
      }
      const addBtn = e.target.closest(".btn-add-cart");
      if (addBtn) {
        const pid = Number(addBtn.dataset.pid);
        const input = document.getElementById(`qty-input-${pid}`);
        const qty = Math.max(1, parseInt(input.value, 10) || 1);
        addToCart(pid, qty);
      }
    });

    // Cart controls
    document.getElementById("cart-items").addEventListener("click", (e) => {
      const dec = e.target.closest("[data-cart-dec]");
      if (dec) return updateCartQty(Number(dec.dataset.cartDec), -1);
      const inc = e.target.closest("[data-cart-inc]");
      if (inc) return updateCartQty(Number(inc.dataset.cartInc), 1);
      const rm = e.target.closest("[data-cart-rm]");
      if (rm) {
        state.cart = state.cart.filter((c) => c.product_id !== Number(rm.dataset.cartRm));
        renderCart();
      }
    });

    document.getElementById("btn-clear-cart").addEventListener("click", () => {
      state.cart = [];
      renderCart();
    });

    document.getElementById("btn-fill-sample").addEventListener("click", () => {
      document.getElementById("customer-name").value = "Nguyễn Minh Khoa";
      document.getElementById("customer-email").value = "khoa.nguyen@example.com";
      document.getElementById("customer-phone").value = "0912345678";
      document.getElementById("shipping-address").value = "Số 1 Đại Cồ Việt, Hai Bà Trưng, Hà Nội";
      document.getElementById("customer-notes").value = "Giao hàng tiêu chuẩn trong giờ hành chính";
    });

    document.getElementById("checkout-form").addEventListener("submit", handleCheckoutSubmit);

    // Tab 2: Orders controls & delegation
    document.getElementById("order-search").addEventListener("input", renderOrders);
    document.getElementById("order-status-filter").addEventListener("change", renderOrders);
    document.getElementById("btn-refresh-orders").addEventListener("click", () => loadOrdersAndReports(false));

    document.getElementById("orders-list").addEventListener("click", async (e) => {
      const btn = e.target.closest("[data-action]");
      if (!btn) return;
      const action = btn.dataset.action;

      if (action === "view-order") {
        return inspectOrderDetail(Number(btn.dataset.id));
      }
      if (action === "open-fulfill") {
        return openFulfillModal(Number(btn.dataset.id));
      }
      if (action === "view-order-report") {
        return inspectOrderReportById(Number(btn.dataset.reportId));
      }
      if (action === "create-reports") {
        const order = state.orders.find((o) => o.id === Number(btn.dataset.id));
        if (!order) return;
        btn.disabled = true;
        try {
          await generateReportsForOrder(order);
          showToast(`Đã tạo báo cáo đơn hàng & sản phẩm cho đơn ${order.order_code}!`, "success");
          await loadOrdersAndReports(false);
        } catch (err) {
          showToast(`Lỗi tạo báo cáo: ${err.message}`, "error");
        } finally {
          btn.disabled = false;
        }
        return;
      }
      if (action === "quick-complete-report") {
        const orderId = Number(btn.dataset.id);
        btn.disabled = true;
        try {
          const updatedOrder = await completeOrderPaymentAndShipping(
            orderId,
            "Thanh toán VNPay & Giao hàng GHN thành công"
          );
          await generateReportsForOrder(updatedOrder);
          showToast(`Đơn ${updatedOrder.order_code} đã hoàn thành & ghi nhận vào báo cáo thống kê!`, "success");
          await loadOrdersAndReports(false);
        } catch (err) {
          showToast(`Lỗi xử lý nhanh đơn #${orderId}: ${err.message}`, "error");
        } finally {
          btn.disabled = false;
        }
      }
    });

    // Confirm fulfillment modal
    document.getElementById("btn-confirm-fulfill").addEventListener("click", async () => {
      const orderId = state.fulfillTargetOrderId;
      if (!orderId) return;
      const btn = document.getElementById("btn-confirm-fulfill");
      const payment = document.getElementById("fulfill-payment").value;
      const shipping = document.getElementById("fulfill-shipping").value;
      btn.disabled = true;
      try {
        const updated = await completeOrderPaymentAndShipping(orderId, `${payment} | ${shipping}`);
        closeModal("modal-fulfill");
        showToast(`Đơn hàng ${updated.order_code} đã cập nhật trạng thái COMPLETED!`, "success");
        await loadOrdersAndReports(false);
      } catch (err) {
        showToast(`Lỗi cập nhật trạng thái đơn: ${err.message}`, "error");
      } finally {
        btn.disabled = false;
      }
    });

    // Tab 3: Reports controls & lookup
    document.getElementById("btn-refresh-reports").addEventListener("click", loadReportsDashboard);
    document.getElementById("btn-lookup-report").addEventListener("click", () => {
      const type = document.getElementById("lookup-type").value;
      const id = parseInt(document.getElementById("lookup-id").value, 10);
      if (!id || id < 1) {
        showToast("Vui lòng nhập ID hợp lệ (>= 1).", "warning");
        return;
      }
      if (type === "orders") inspectOrderReportById(id);
      else inspectProductReportById(id);
    });

    document.getElementById("product-reports-tbody").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-inspect-product-report]");
      if (btn) inspectProductReportById(Number(btn.dataset.inspectProductReport));
    });

    document.getElementById("order-reports-tbody").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-inspect-order-report]");
      if (btn) inspectOrderReportById(Number(btn.dataset.inspectOrderReport));
    });

    // API Drawer controls
    const drawer = document.getElementById("api-drawer");
    const toggleBtn = document.getElementById("btn-toggle-logs");
    toggleBtn.addEventListener("click", () => {
      const willOpen = drawer.classList.contains("hidden");
      drawer.classList.toggle("hidden", !willOpen);
      toggleBtn.setAttribute("aria-expanded", String(willOpen));
    });
    document.getElementById("btn-close-logs").addEventListener("click", () => {
      drawer.classList.add("hidden");
      toggleBtn.setAttribute("aria-expanded", "false");
    });
    document.getElementById("btn-clear-logs").addEventListener("click", () => {
      state.apiLogs = [];
      document.getElementById("api-log-count").textContent = "0";
      renderApiLogs();
    });
    document.querySelectorAll("[data-log-filter]").forEach((pill) => {
      pill.addEventListener("click", () => {
        state.logFilter = pill.dataset.logFilter;
        document.querySelectorAll("[data-log-filter]").forEach((p) => p.classList.remove("is-active"));
        pill.classList.add("is-active");
        renderApiLogs();
      });
    });

    // Settings Modal
    document.getElementById("btn-open-settings").addEventListener("click", () => {
      document.getElementById("cfg-product-url").value = state.config.productUrl;
      document.getElementById("cfg-order-url").value = state.config.orderUrl;
      document.getElementById("cfg-report-url").value = state.config.reportUrl;
      document.getElementById("cfg-report-token").value = reportToken;
      openModal("modal-settings");
    });
    document.getElementById("btn-reset-settings").addEventListener("click", () => {
      document.getElementById("cfg-product-url").value = DEFAULT_CONFIG.productUrl;
      document.getElementById("cfg-order-url").value = DEFAULT_CONFIG.orderUrl;
      document.getElementById("cfg-report-url").value = DEFAULT_CONFIG.reportUrl;
      document.getElementById("cfg-report-token").value = "";
    });
    document.getElementById("settings-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      reportToken = document.getElementById("cfg-report-token").value.trim();
      saveConfig({
        productUrl: document.getElementById("cfg-product-url").value.trim(),
        orderUrl: document.getElementById("cfg-order-url").value.trim(),
        reportUrl: document.getElementById("cfg-report-url").value.trim(),
      });
      closeModal("modal-settings");
      showToast("Đã cập nhật cấu hình cổng dịch vụ SOA.", "success");
      await checkAllHealth();
      switchTab(state.activeTab);
    });

    // Close modals via buttons, backdrop, or Escape key
    document.querySelectorAll("[data-close-modal]").forEach((btn) => {
      btn.addEventListener("click", () => closeModal(btn.dataset.closeModal));
    });
    document.querySelectorAll(".modal-backdrop").forEach((backdrop) => {
      backdrop.addEventListener("click", (e) => {
        if (e.target === backdrop) closeModal(backdrop.id);
      });
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        document.querySelectorAll(".modal-backdrop:not(.hidden)").forEach((m) => m.classList.add("hidden"));
      }
    });
  }

  // ---------- Init ----------
  async function init() {
    syncSwaggerLinks();
    bindEvents();
    await checkAllHealth();
    await Promise.all([loadProducts(), loadOrdersAndReports(true)]);
    setInterval(checkAllHealth, 20000);
  }

  document.addEventListener("DOMContentLoaded", init);
})();
