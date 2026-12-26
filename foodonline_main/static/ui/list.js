/* Filter chips on restaurant lists. Works on the rows already on the page. */
(function () {
  var rl = document.getElementById('rl'); if (!rl) return;
  var chips = document.querySelectorAll('[data-filter]'), cnt = document.getElementById('cnt'), empty = document.getElementById('rl-empty');
  function apply(k) {
    var n = 0;
    rl.querySelectorAll('.rrow').forEach(function (r) {
      var open = r.dataset.open === '1' && r.dataset.out !== '1', rating = parseFloat(r.dataset.rating) || 0, km = parseFloat(r.dataset.km);
      var show = k === 'all' || (k === 'open' && open) || (k === 'top' && rating >= 4.4) || (k === 'near' && !isNaN(km) && km <= 5);
      r.style.display = show ? '' : 'none'; if (show) n++;
    });
    chips.forEach(function (c) { c.classList.toggle('on', c.dataset.filter === k); c.setAttribute('aria-pressed', c.dataset.filter === k); });
    if (cnt) cnt.textContent = n + ' restaurant' + (n === 1 ? '' : 's');
    if (empty) empty.style.display = n ? 'none' : '';
  }
  chips.forEach(function (c) { c.addEventListener('click', function () { apply(c.dataset.filter); }); });
})();
