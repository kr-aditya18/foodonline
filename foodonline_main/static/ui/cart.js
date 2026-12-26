/* Cart actions for the new UI. Same endpoints, ids and JSON as the old custom.js. */
$(function () {
  function ajax(url, ok) {
    $.ajax({ type: 'GET', url: url, headers: { 'X-Requested-With': 'XMLHttpRequest' },
      success: function (r) {
        if (r.status === 'login_required') { UI.modal({ title: 'Login first', desc: 'You need to be logged in to add items to your cart.', primaryText: 'Login', secondaryText: 'Maybe later', onPrimary: function () { location.href = '/accounts/login/'; } }); return; }
        if (r.status === 'restaurant_closed') { UI.modal({ title: 'Restaurant is closed', desc: 'This restaurant is not taking orders right now. Please check the opening hours.', primaryText: 'Got it' }); return; }
        if (r.status === 'failed') { UI.modal({ title: 'Something went wrong', desc: r.message || 'Please try again.', primaryText: 'Got it' }); return; }
        ok(r);
      },
      error: function () { UI.modal({ title: 'No connection', desc: 'Please check your internet and try again.', primaryText: 'OK' }); } });
  }
  function amounts(a) {
    if (!a) return;
    $('#subtotal').text(a.subtotal); $('#grand_total').text(a.grand_total);
    if (a.tax_dict) $.each(a.tax_dict, function (t, b) { $.each(b, function (p, v) { $('#tax-' + t).text(v); }); });
    if (a.subtotal == 0) $('[id^="tax-"]').text('0');
  }
  function ctl(id, q) {
    var w = document.querySelector('.dish-ctl[data-food="' + id + '"]'); if (!w) return;
    w.classList.toggle('has', q > 0);
  }
  function changed() { document.dispatchEvent(new Event('cart:changed')); }
  window.UICart = { ctl: ctl };
  function bump() { var c = $('#cart_counter'); c.removeClass('bump'); void c[0] && c[0].offsetWidth; c.addClass('bump'); }
  function checkEmpty() {
    if ($('#menu-item-list-6272 ul li').length === 0) {
      $('#menu-item-list-6272 ul').hide(); $('#empty-cart').show();
      amounts({ subtotal: 0, grand_total: 0, tax_dict: {} }); $('[id^="tax-"]').text('0');
    }
  }
  $(document).on('click', '.add_to_cart', function (e) {
    e.preventDefault(); var url = $(this).data('url'), id = $(this).data('id');
    try { var la = localStorage.getItem('nav_lat'), lo = localStorage.getItem('nav_lng'); if (la && lo) url += (url.indexOf('?') > -1 ? '&' : '?') + 'lat=' + encodeURIComponent(la) + '&lng=' + encodeURIComponent(lo); } catch (x) {}
    ajax(url, function (r) { $('#cart_counter').text(r.cart_counter.cart_count); bump(); $('#qty-' + id).text(r.qty); ctl(id, r.qty); amounts(r.cart_amount); UI.toast('success', 'Added to cart'); changed(); });
  });
  $(document).on('click', '.decrease_cart', function (e) {
    e.preventDefault(); var url = $(this).data('url'), id = $(this).data('id');
    var $li = $(this).closest('li'), liId = $li.attr('id') || '', onCart = liId.indexOf('cart-item-') === 0, cid = onCart ? liId.replace('cart-item-', '') : null;
    ajax(url, function (r) {
      $('#cart_counter').text(r.cart_counter.cart_count); amounts(r.cart_amount);
      if (r.qty === 0 && onCart) { $('#cart-item-' + cid).fadeOut(250, function () { $(this).remove(); UI.toast('info', 'Item removed'); checkEmpty(); }); }
      else { $('#qty-' + id).text(r.qty); ctl(id, r.qty); UI.toast('info', r.qty === 0 ? 'Item removed' : 'Quantity updated', r.qty ? 'Now ' + r.qty + ' in cart' : ''); }
      changed();
    });
  });
  $(document).on('click', '.delete_cart', function (e) {
    e.preventDefault(); var url = $(this).data('url'), cid = $(this).data('id');
    UI.modal({ title: 'Remove this item?', desc: 'It will be removed from your cart.', primaryText: 'Remove', secondaryText: 'Cancel', danger: true,
      onPrimary: function () { ajax(url, function (r) { $('#cart-item-' + cid).fadeOut(250, function () { $(this).remove(); $('#cart_counter').text(r.cart_counter.cart_count); amounts(r.cart_amount); UI.toast('info', 'Item removed'); checkEmpty(); changed(); }); }); } });
  });
});
