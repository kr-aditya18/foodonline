/* Home search: ask for a location when a distance is chosen without one. */
(function () {
  var f = document.getElementById('home-search-form'); if (!f) return;
  var w = document.getElementById('radius-warning');
  f.addEventListener('submit', function (e) {
    var r = document.getElementById('radius').value;
    var has = document.getElementById('id_search_lat').value || document.getElementById('id_search_location').value.trim();
    if (r && !has) { e.preventDefault(); e.stopImmediatePropagation(); if (w) w.classList.add('show'); document.getElementById('id_search_location').focus(); if (window.UI) UI.hideLoader(); }
  }, true);
  ['id_search_location', 'radius'].forEach(function (id) { document.getElementById(id).addEventListener('input', function () { if (w) w.classList.remove('show'); }); });
})();
