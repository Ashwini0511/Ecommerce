/* Progressive enhancement only: every page works without JavaScript (forms post normally). */
(function () {
  "use strict";
  var $ = function (sel, root) { return (root || document).querySelector(sel); };
  var $$ = function (sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); };

  // ---- mobile navigation ----
  var toggle = $(".nav-toggle"), panel = $("#mobile-nav");
  function setNav(open) {
    if (!panel) return;
    panel.hidden = !open;
    if (toggle) toggle.setAttribute("aria-expanded", String(open));
    document.body.style.overflow = open ? "hidden" : "";
  }
  if (toggle && panel) {
    toggle.addEventListener("click", function () { setNav(panel.hidden); });
    panel.addEventListener("click", function (e) { if (e.target === panel || e.target.closest(".nav-close")) setNav(false); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") setNav(false); });
  }

  // ---- dropdown <details> close on outside click / Esc ----
  document.addEventListener("click", function (e) {
    $$("details.user-menu[open], details.mega[open]").forEach(function (d) { if (!d.contains(e.target)) d.removeAttribute("open"); });
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") $$("details.user-menu[open], details.mega[open]").forEach(function (d) { d.removeAttribute("open"); });
  });

  // ---- dismissible alerts ----
  $$("[data-dismissible] .alert-close").forEach(function (btn) {
    btn.addEventListener("click", function () { btn.closest(".alert").remove(); });
  });

  // ---- confirm dialogs ----
  document.addEventListener("submit", function (e) {
    var msg = e.target.getAttribute("data-confirm") || (e.submitter && e.submitter.getAttribute("data-confirm"));
    if (msg && !window.confirm(msg)) e.preventDefault();
  });

  // ---- auto-submit selects (sorting etc.) ----
  $$("[data-autosubmit]").forEach(function (el) {
    el.addEventListener("change", function () { el.form.submit(); });
  });

  // ---- filter panel on small screens ----
  var filterBtn = $(".filter-toggle"), filters = $(".filters");
  if (filterBtn && filters) {
    filterBtn.addEventListener("click", function () {
      var open = filters.classList.toggle("is-open");
      filterBtn.setAttribute("aria-expanded", String(open));
    });
  }

  // ---- quantity stepper ----
  $$(".qty").forEach(function (box) {
    var input = $("input", box);
    box.addEventListener("click", function (e) {
      var btn = e.target.closest("[data-step]");
      if (!btn) return;
      var max = parseInt(input.max || "20", 10), min = parseInt(input.min || "1", 10);
      var next = (parseInt(input.value, 10) || 1) + parseInt(btn.getAttribute("data-step"), 10);
      input.value = Math.max(min, Math.min(max, next));
      input.dispatchEvent(new Event("change", { bubbles: true }));
    });
  });

  // ---- gallery ----
  var mainImg = $("#gallery-main-img");
  $$(".thumb").forEach(function (t) {
    t.addEventListener("click", function () {
      if (!mainImg) return;
      mainImg.src = t.getAttribute("data-src");
      mainImg.alt = t.getAttribute("data-alt") || mainImg.alt;
      $$(".thumb").forEach(function (o) { o.classList.remove("is-active"); });
      t.classList.add("is-active");
    });
  });

  // ---- product variant selector ----
  var dataEl = $("#variant-data");
  if (dataEl) {
    var variants = JSON.parse(dataEl.textContent), byId = {};
    variants.forEach(function (v) { byId[v.id] = v; });
    var money = function (n) {
      var s = Number(n).toLocaleString("en-IN", { minimumFractionDigits: n % 1 ? 2 : 0, maximumFractionDigits: 2 });
      return "₹" + s;
    };
    var els = {
      price: $("#vp-price"), old: $("#vp-old"), stock: $("#vp-stock"), sku: $("#vp-sku"), dims: $("#vp-dims"),
      weight: $("#vp-weight"), qty: $("#qty-input"), add: $("#btn-add"), buy: $("#btn-buy"), hidden: $$(".variant-id-input")
    };
    var show = function (el, text) { if (!el) return; var row = el.closest("[data-row]"); el.textContent = text || ""; if (row) row.hidden = !text; };
    var apply = function (id) {
      var v = byId[id]; if (!v) return;
      els.price.textContent = money(v.price);
      if (els.old) { els.old.textContent = v.compare ? money(v.compare) : ""; els.old.hidden = !v.compare; }
      els.stock.className = "stock-note " + (!v.in_stock ? "out-stock" : v.low ? "low-stock" : "in-stock");
      els.stock.textContent = !v.in_stock ? "Out of stock" : v.low ? "Only " + v.stock + " left" : "In stock";
      show(els.sku, v.sku); show(els.dims, v.dims); show(els.weight, v.weight);
      els.hidden.forEach(function (h) { h.value = v.id; });
      if (els.qty) { els.qty.max = v.max; if (parseInt(els.qty.value, 10) > v.max) els.qty.value = Math.max(1, v.max); }
      [els.add, els.buy].forEach(function (b) { if (b) b.disabled = !v.in_stock; });
    };
    $$("input[name=variant_choice]").forEach(function (r) {
      r.addEventListener("change", function () { apply(parseInt(r.value, 10)); });
    });
    var checked = $("input[name=variant_choice]:checked");
    if (checked) apply(parseInt(checked.value, 10));
    // keep both qty inputs in sync (add-to-cart & buy-now forms)
    if (els.qty) els.qty.addEventListener("change", function () { $$(".qty-mirror").forEach(function (m) { m.value = els.qty.value; }); });
  }
})();
