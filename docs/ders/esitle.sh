#!/bin/sh
# Telefon sayfasının ders ekranı uygulamadakiyle aynı dosyalardır: değişince bunu çalıştır (test denetler).
cd "$(dirname "$0")/../../gamm/ui" && for f in ders.css js/dom.js js/hat.js js/ss.js js/stages/ders.js js/ders/ogretmen.js js/ders/notlar.js js/ders/parca.js; do cp "$f" "../../docs/ders/$f"; done
