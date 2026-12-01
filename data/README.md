# Datos del informe (modelo de datos en Excel)

El contenido del informe **no está en el código**: vive en libros Excel, uno por carpeta, como tablas relacionadas por llaves (`id`, `gid`, `linea_id`, `orden`). Se edita en Excel y se publica con un comando.

## Actualizar
1. Editar el Excel correspondiente (o reemplazar sus hojas con la nueva extracción) y actualizar su hoja `meta` (`extraido`, y `seguimiento`/`corte` si aplica).
2. `pip install openpyxl` (una sola vez) y `python scripts/bundle_data.py`: valida el modelo y regenera `data-bundle.js`. Con `--check` solo valida.
3. Commit y push a `main`; GitHub Pages publica solo.

## Modelo de datos

| Carpeta / libro | Hojas (tablas) | Llaves | Fuente |
|---|---|---|---|
| `pdi/pdi.xlsx` | `identidad`, `valores`, `lineas`, `objetivos`, `metas`, `ciclo`, `hallazgos`, `tendencias`, `pei`, `hitos` | `lineas.id` → `objetivos.linea_id`; `objetivos.id` → `metas.objetivo_id` | PDI 2026-2030 oficial |
| `contexto/contexto.xlsx` | `dofa`, `dofa_2026`, `dofa_2026_items`, `pestel`, `pestel_hallazgos`, `pestel_2026`, `pestel_2026_temas`, `pestel_2026_items` | `cuadrante` (F,O,D,A); `categoria` = `orden` de `pestel`/`pestel_2026` | Direccionamiento Estratégico |
| `proyectos/proyectos.xlsx` | `meta`, `proyectos` | `gid` (línea en `linea` = `lineas.id`) | Portafolio PMO «PDI 2026 - 2030» |
| `fichas/fichas.xlsx` | `meta`, `fichas`, `fases`, `tareas`, `entregables` | `gid` = `proyectos.gid`; `tareas.tipo` = proximas / vencidas / pendientes | PMO + Excel de entregables |
| `cmi/cmi.xlsx` | `meta`, `indicadores` | `id` del indicador; `linea` = `lineas.id` | SGING (CMI estratégico) |
| `retos/retos.xlsx` | `meta`, `institucional`, `lineas`, `objetivos`, `unidades` | `objetivos.linea` = nombre en `lineas.linea` | Base de Retos PDI 2026-2030 |

## Reglas al editar
- No cambiar los nombres de hojas ni de columnas (primera fila). Se pueden agregar filas.
- Los textos con apariencia de número (`gid`, `id`, años) deben quedar como texto; el empaquetador los normaliza.
- Celdas vacías = sin dato (el informe muestra «—»). El `orden` define el orden de aparición.
- El validador comprueba: ids duplicados, proyectos sin ficha o ficha huérfana, líneas inválidas, porcentajes fuera de 0–100, fechas invertidas, indicadores con cumplimiento sin nivel y fechas de extracción.
