# Informe Interactivo Poli 2026

Informe de gestión 2026 · PDI 2026-2030 · Politécnico Grancolombiano.

Sitio estático: se publica en GitHub Pages con `.github/workflows/static.yml` al hacer push a `main`. Los datos viven en `data/` como libros Excel (modelo de datos, ver `data/README.md`); se publican con `python scripts/bundle_data.py`, que genera `data-bundle.js`. Para verlo en local: `python -m http.server 8080` y abrir `http://localhost:8080/`.
