/* "Your order" side panel on the restaurant page. Reads /marketplace/cart/summary/ and draws the bill. */
(function () {
  var box = document.getElementById('order-panel'); if (!box) return;
  var url = box.dataset.url, cartUrl = box.dataset.cart, loginUrl = box.dataset.login;
  function inr(n) { return '₹' + Number(n).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
  function el(t, c, x) { var e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; }
  function bill(label, val, cls, lc) { var r = el('div', 'bill' + (cls ? ' ' + cls : '')); r.appendChild(el('span', lc || '', label)); r.appendChild(el('span', '', val)); return r; }
  function draw(d) {
    box.textContent = '';
    if (!d.authenticated) { var a = el('p', 'muted sm', 'Log in as a customer to start an order.'); box.appendChild(a); var b = el('a', 'btn primary block', 'Log in'); b.href = loginUrl; b.style.marginTop = '14px'; box.appendChild(b); return; }
    if (!d.lines.length) { box.appendChild(el('p', 'muted sm', 'Nothing here yet. Add a dish to see your bill.')); return; }
    d.lines.forEach(function (l) { box.appendChild(bill(l.qty + ' × ' + l.name, inr(l.amount))); });
    var t = el('div'); t.style.cssText = 'border-top:1px solid var(--line);margin-top:10px;padding-top:10px';
    t.appendChild(bill('Food', inr(d.subtotal), '', 'muted')); t.appendChild(bill('Tax', inr(d.tax), '', 'muted'));
    if (parseFloat(d.offer_amount) > 0) t.appendChild(bill(d.offer_label || 'Offer', '−' + inr(d.offer_amount), 'ok'));
    t.appendChild(bill('Total', inr(d.payable), 'tot')); box.appendChild(t);
    if (d.nudge) { var n = el('p', 'note'); n.style.marginTop = '12px'; n.appendChild(document.createTextNode('Add ')); n.appendChild(el('b', '', '₹' + d.nudge)); n.appendChild(document.createTextNode(' more food to get 50% off, up to ₹100.')); box.appendChild(n); }
    var g = el('a', 'btn primary block lg', 'Review cart'); g.href = cartUrl; g.style.marginTop = '16px'; box.appendChild(g);
  }
  function load() { fetch(url, { credentials: 'same-origin', headers: { 'X-Requested-With': 'XMLHttpRequest' } }).then(function (r) { return r.json(); }).then(draw).catch(function () {}); }
  document.addEventListener('cart:changed', load); load();
})();
