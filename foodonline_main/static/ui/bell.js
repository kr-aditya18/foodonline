/* Notification bell: unread count on load, list when opened, marks all read on open. */
(function () {
  var btn = document.getElementById('bell-btn'); if (!btn) return;
  var cnt = document.getElementById('bell-count'), list = document.getElementById('bell-list');
  function csrf() { var m = document.querySelector('meta[name=csrf-token]'); if (m) return m.content; var c = document.cookie.match(/csrftoken=([^;]+)/); return c ? c[1] : ''; }
  function setCount(n) { cnt.textContent = n > 9 ? '9+' : n; cnt.hidden = !n; }
  function el(t, c, x) { var e = document.createElement(t); if (c) e.className = c; if (x) e.textContent = x; return e; }
  function load(render) {
    fetch(btn.dataset.feed, { credentials: 'same-origin' }).then(function (r) { return r.json(); }).then(function (d) {
      setCount(d.unread); if (!render) return;
      list.textContent = '';
      if (!d.items.length) { list.appendChild(el('p', 'muted sm', 'Nothing yet. Order updates show up here.')).style.padding = '8px 12px'; return; }
      d.items.forEach(function (n) {
        var a = el('a', 'nitem' + (n.read ? '' : ' unread')); a.href = n.url || '#';
        a.appendChild(el('b', '', n.title)); if (n.body) a.appendChild(el('span', 'muted xs', n.body)); a.appendChild(el('span', 'muted xs', n.at));
        list.appendChild(a);
      });
    }).catch(function () {});
  }
  load(false);
  btn.addEventListener('click', function () {
    load(true);
    fetch(btn.dataset.read, { method: 'POST', credentials: 'same-origin', headers: { 'X-CSRFToken': csrf() } }).then(function () { setTimeout(function () { setCount(0); }, 600); });
  });
})();
