// Pin-drop map (Leaflet + OpenStreetMap tiles: free, no API key).
// Works with #pin-map, #id_latitude, #id_longitude. Optional button #pin-locate.
(function () {
    function init() {
        var el = document.getElementById('pin-map');
        if (!el || typeof L === 'undefined') return;
        var latEl = document.getElementById('id_latitude');
        var lngEl = document.getElementById('id_longitude');
        if (!latEl || !lngEl) return;

        var lat = parseFloat(latEl.value), lng = parseFloat(lngEl.value);
        var has = isFinite(lat) && isFinite(lng) && !(lat === 0 && lng === 0);
        var map = L.map(el).setView(has ? [lat, lng] : [20.5937, 78.9629], has ? 16 : 4);
        L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
            maxZoom: 19, attribution: '&copy; OpenStreetMap contributors'
        }).addTo(map);

        var marker = null;
        function put(la, lo, zoom) {
            latEl.value = (+la).toFixed(6);
            lngEl.value = (+lo).toFixed(6);
            if (!marker) {
                marker = L.marker([la, lo], {draggable: true}).addTo(map);
                marker.on('dragend', function () {
                    var p = marker.getLatLng();
                    put(p.lat, p.lng);
                });
            } else {
                marker.setLatLng([la, lo]);
            }
            if (zoom) map.setView([la, lo], zoom);
        }
        if (has) put(lat, lng);
        map.on('click', function (e) { put(e.latlng.lat, e.latlng.lng); });

        // address autocomplete calls this when a suggestion is chosen
        window.foPinSet = function (la, lo) { put(parseFloat(la), parseFloat(lo), 17); };

        var btn = document.getElementById('pin-locate');
        if (btn) btn.addEventListener('click', function () {
            if (!navigator.geolocation) { alert('Location is not supported in this browser.'); return; }
            navigator.geolocation.getCurrentPosition(function (pos) {
                put(pos.coords.latitude, pos.coords.longitude, 17);
            }, function () { alert('Could not get your location. Tap the map instead.'); },
            {enableHighAccuracy: true, timeout: 10000});
        });
        setTimeout(function () { map.invalidateSize(); }, 300);
    }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
