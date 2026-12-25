/* Password rules + strength meter + match message. Same ids as the old custom.js. */
(function () {
  var box = document.getElementById('pwd-criteria'), pw = document.getElementById('id_password');
  if (!box || !pw) return;
  var cf = document.getElementById('id_confirm_password'), fill = document.getElementById('pwd-strength-fill'),
      msg = document.getElementById('confirm-match-msg'), btn = document.getElementById('btn-next-restaurant-information');
  var rules = [['crit-length', function (v) { return v.length >= 8; }], ['crit-upper', function (v) { return /[A-Z]/.test(v); }],
    ['crit-lower', function (v) { return /[a-z]/.test(v); }], ['crit-number', function (v) { return /[0-9]/.test(v); }],
    ['crit-special', function (v) { return /[^A-Za-z0-9]/.test(v); }]];
  function update() {
    var v = pw.value, score = 0;
    rules.forEach(function (r) { var el = document.getElementById(r[0]), ok = r[1](v); if (ok) score++; if (el) { el.classList.toggle('met', ok); el.classList.toggle('unmet', !ok); } });
    if (fill) { fill.style.width = (score / rules.length * 100) + '%'; fill.style.background = score < 3 ? 'var(--bad)' : score < 5 ? 'var(--warn)' : 'var(--ok)'; }
    var same = cf ? pw.value === cf.value : true;
    if (msg && cf) { msg.className = 'xs ' + (!cf.value ? '' : same ? 'ok' : 'bad'); msg.textContent = !cf.value ? '' : same ? 'Passwords match' : 'Passwords do not match'; }
    if (btn) btn.disabled = !(score === rules.length && same);
  }
  pw.addEventListener('focus', function () { box.classList.add('visible'); });
  pw.addEventListener('input', update); if (cf) cf.addEventListener('input', update);
  update();
})();
