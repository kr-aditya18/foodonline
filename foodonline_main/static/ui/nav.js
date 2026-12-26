/* Mobile drawer. Keeps the old ids: #nav-hamburger, #mobile-drawer */
(function () {
  var b = document.getElementById('nav-hamburger'), d = document.getElementById('mobile-drawer');
  if (!b || !d) return;
  b.addEventListener('click', function () {
    var open = d.classList.toggle('open'); b.setAttribute('aria-expanded', open);
  });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && d.classList.contains('open')) { d.classList.remove('open'); b.setAttribute('aria-expanded', 'false'); b.focus(); } });
  var ml = document.getElementById('nav-location-input-mobile'), dl = document.getElementById('nav-location-input');
  if (ml && dl) { try { var at = parseInt(localStorage.getItem('nav_saved_at'), 10) || 0, s = localStorage.getItem('nav_location_label'); if (s && at && Date.now() - at < 21600000) ml.value = s; } catch (e) {} }
})();
(function () {
  var desk = document.getElementById('nav-location-input'), mob = document.getElementById('nav-location-input-mobile');
  if (desk && mob) {
    desk.addEventListener('input', function () { mob.value = desk.value; });
    mob.addEventListener('input', function () { desk.value = mob.value; });
  }
  var md = document.getElementById('nav-detect-btn-mobile'), dd = document.getElementById('nav-detect-btn');
  if (md && dd) md.addEventListener('click', function () { dd.click(); });
})();
/* Small pop-up menus: <button data-pop="id"> opens <div id="id" class="menu-pop"> */
(function () {
  function closeAll(except) {
    document.querySelectorAll('.menu-pop:not([hidden])').forEach(function (m) {
      if (m === except) return; m.hidden = true;
      var b = document.querySelector('[data-pop="' + m.id + '"]'); if (b) b.setAttribute('aria-expanded', 'false');
    });
  }
  document.addEventListener('click', function (e) {
    var b = e.target.closest('[data-pop]');
    if (!b) { if (!e.target.closest('.menu-pop')) closeAll(); return; }
    var m = document.getElementById(b.getAttribute('data-pop')); if (!m) return;
    closeAll(m); m.hidden = !m.hidden; b.setAttribute('aria-expanded', String(!m.hidden));
  });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') closeAll(); });
})();
