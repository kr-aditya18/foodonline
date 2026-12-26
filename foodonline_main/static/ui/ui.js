/* FoodOnline new UI: theme toggle, page transitions, toast, modal. No dependencies. */
(function () {
  'use strict';
  var root = document.documentElement;
  var $ = function (s, c) { return (c || document).querySelector(s); };
  var reduce = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* ---- theme: follows the system; saved only when the person picks one ---- */
  function applyTheme(t) { if (t === 'light' || t === 'dark') root.setAttribute('data-theme', t); else root.removeAttribute('data-theme'); }
  try { applyTheme(localStorage.getItem('fo-theme')); } catch (e) {}
  function isDark() {
    var t = root.getAttribute('data-theme');
    return t ? t === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
  }
  document.addEventListener('click', function (e) {
    var b = e.target.closest('[data-theme-toggle]'); if (!b) return;
    var next = isDark() ? 'light' : 'dark';
    applyTheme(next); try { localStorage.setItem('fo-theme', next); } catch (er) {}
    b.setAttribute('aria-pressed', next === 'dark');
  });

  /* ---- toast ---- */
  var toasts;
  function toast(type, title, sub) {
    if (!toasts) { toasts = document.getElementById('toasts'); if (!toasts) return; }
    var t = document.createElement('div');
    t.className = 'toast'; t.setAttribute('role', 'status');
    var b = document.createElement('b'); b.textContent = title || '';
    t.appendChild(b);
    if (sub) { var s = document.createElement('span'); s.textContent = sub; t.appendChild(s); }
    toasts.appendChild(t);
    setTimeout(function () { t.style.opacity = '0'; t.style.transition = 'opacity .3s'; setTimeout(function () { t.remove(); }, 320); }, type === 'error' ? 4200 : 2400);
  }

  /* ---- modal ---- */
  var lastFocus;
  function closeModal() { var m = document.getElementById('food-overlay'); if (!m) return; m.classList.remove('on'); if (lastFocus && lastFocus.focus) lastFocus.focus(); }
  function modal(cfg) {
    var m = document.getElementById('food-overlay'); if (!m) return;
    lastFocus = document.activeElement;
    $('#modal-title', m).textContent = cfg.title || '';
    $('#modal-desc', m).textContent = cfg.desc || '';
    var act = $('#modal-actions', m); act.textContent = '';
    if (cfg.secondaryText) {
      var s = document.createElement('button'); s.type = 'button'; s.className = 'btn quiet'; s.textContent = cfg.secondaryText; s.onclick = closeModal; act.appendChild(s);
    }
    if (cfg.primaryText) {
      var p = document.createElement('button'); p.type = 'button'; p.className = 'btn primary' + (cfg.danger ? ' danger' : ''); p.textContent = cfg.primaryText;
      p.onclick = function () { closeModal(); if (cfg.onPrimary) cfg.onPrimary(); }; act.appendChild(p);
    }
    m.onclick = function (e) { if (e.target === m) closeModal(); };
    m.classList.add('on');
    (act.lastChild || m).focus && (act.lastChild || m).focus();
  }
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') closeModal(); });

  /* ---- page transition: food spinner, only if a page is slow ---- */
  var loader, timer;
  var TXT = ['Heating up the kitchen', 'Plating your page', 'Chopping the onions', 'Warming the oven', 'Stirring the pot'];
  function showLoader() {
    loader = loader || document.getElementById('loader'); if (!loader) return;
    var t = document.getElementById('loadtxt'); if (t) t.textContent = TXT[Math.floor(Math.random() * TXT.length)];
    clearTimeout(timer);
    timer = setTimeout(function () { loader.classList.add('on'); }, 150);
  }
  function hideLoader() { clearTimeout(timer); loader = loader || document.getElementById('loader'); if (loader) loader.classList.remove('on'); }
  window.addEventListener('pageshow', hideLoader);
  document.addEventListener('click', function (e) {
    if (e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    var a = e.target.closest('a[href]'); if (!a) return;
    if (a.target && a.target !== '_self') return;
    if (a.hasAttribute('download') || a.hasAttribute('data-no-loader')) return;
    var h = a.getAttribute('href');
    if (!h || h.charAt(0) === '#' || /^(mailto|tel|javascript):/i.test(h)) return;
    if (a.origin !== location.origin) return;
    if (a.pathname === location.pathname && a.search === location.search && a.hash) return;
    showLoader();
  });
  document.addEventListener('submit', function (e) {
    var f = e.target; if (e.defaultPrevented || f.hasAttribute('data-no-loader')) return;
    setTimeout(function () { if (!e.defaultPrevented) showLoader(); }, 0);
  });

  /* ---- header shadow, drawer, reveal on scroll ---- */
  var hdr = $('header.top');
  function onScroll() { if (hdr) hdr.classList.toggle('stuck', window.scrollY > 4); }
  window.addEventListener('scroll', onScroll, { passive: true }); onScroll();

  function initReveal() {
    var els = document.querySelectorAll('.rv');
    if (!('IntersectionObserver' in window) || reduce) { els.forEach(function (n) { n.classList.add('in'); }); return; }
    var io = new IntersectionObserver(function (en) { en.forEach(function (x) { if (x.isIntersecting) { x.target.classList.add('in'); io.unobserve(x.target); } }); }, { threshold: .12 });
    els.forEach(function (n) { io.observe(n); });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initReveal); else initReveal();

  /* headline: words rise in one by one (skipped for reduced motion) */
  function splitWords() {
    if (reduce) return;
    document.querySelectorAll('.hero').forEach(function (h) {
      var i = 0;
      (function walk(n) {
        Array.prototype.slice.call(n.childNodes).forEach(function (c) {
          if (c.nodeType === 3) {
            var f = document.createDocumentFragment();
            c.nodeValue.split(/(\s+)/).forEach(function (t) {
              if (!t) return;
              if (/^\s+$/.test(t)) { f.appendChild(document.createTextNode(' ')); return; }
              var sp = document.createElement('span'); sp.className = 'w'; sp.style.setProperty('--i', i++); sp.textContent = t; f.appendChild(sp);
            });
            n.replaceChild(f, c);
          } else if (c.nodeType === 1) walk(c);
        });
      })(h);
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', splitWords); else splitWords();

  /* alert() from legacy scripts becomes a toast */
  window.alert = function (m) { toast('error', String(m)); };
  window.UI = { toast: toast, modal: modal, closeModal: closeModal, showLoader: showLoader, hideLoader: hideLoader };
})();

/* Confirm before destructive actions: <form data-confirm="..."> or <button data-confirm="..."> */
(function () {
  document.addEventListener('click', function (e) {
    var b = e.target.closest('button[data-confirm],a[data-confirm]'), f = e.target.closest('form[data-confirm]');
    var el = b || (f && e.target.closest('button[type=submit],input[type=submit]') ? f : null);
    if (!el || el.dataset.confirmed) return;
    var msg = el.dataset.confirm; if (!msg) return;
    e.preventDefault(); e.stopPropagation();
    var btn = b || e.target.closest('button[type=submit],input[type=submit]');
    window.UI.modal({ title: 'Are you sure?', desc: msg, primaryText: 'Yes, continue', secondaryText: 'Cancel', danger: true,
      onPrimary: function () {
        var form = btn && btn.form ? btn.form : f;
        el.dataset.confirmed = '1';
        if (b && b.tagName === 'A') { location.href = b.href; return; }
        if (form && form.requestSubmit) form.requestSubmit(btn); else if (form) form.submit();
      } });
  }, true);
})();
