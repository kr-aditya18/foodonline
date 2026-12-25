/* Mobile drawer. Keeps the old ids: #nav-hamburger, #mobile-drawer */
(function () {
  var b = document.getElementById('nav-hamburger'), d = document.getElementById('mobile-drawer');
  if (!b || !d) return;
  b.addEventListener('click', function () {
    var open = d.classList.toggle('open'); b.setAttribute('aria-expanded', open);
  });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && d.classList.contains('open')) { d.classList.remove('open'); b.setAttribute('aria-expanded', 'false'); b.focus(); } });
  var ml = document.getElementById('nav-location-input-mobile'), dl = document.getElementById('nav-location-input');
  if (ml && dl) { try { var s = localStorage.getItem('nav_location_label'); if (s) ml.value = s; } catch (e) {} }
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
