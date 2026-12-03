# Catálogo de microdatos del INEI

Página web que ordena todas las bases del [portal de microdatos del INEI](https://proyectos.inei.gob.pe/microdatos/) de lo general al dato, para saber qué hay, desde cuándo y qué contiene cada base antes de descargarla.

**Autor:** Dante Baldeon Molleda, Principal Data Scientist

**Página:** https://dbaldeonm.github.io/microdatos-inei/

## Qué contiene

Cada base se ubica en seis pasos:

```
Ámbito › Familia (nivel) › Serie (subnivel) › Año › Periodo (periodicidad) › Módulo › Variables
```

| Nivel | Ejemplo |
|---|---|
| Ámbito | Personas y hogares · Empresas y producción · Instituciones y servicios |
| Familia | ENAHO, ENDES, EPE/EPEN, ENAPRES, ENUT·ENARES, EEA, ENA·CENAGRO, RENAMU… (13) |
| Serie | ENAHO principal (metodología actual), ENAHO 1997–2003, ENAHO Panel… (63) |
| Año | 1994 a 2026 |
| Periodo | Anual, trimestral, trimestre móvil, panel o por departamento/ciudad (954 periodos) |
| Módulo | 6 158 módulos con su unidad estadística, número de filas y de variables, y descarga en CSV, SPSS o STATA |
| Variables | Diccionario de 16 series principales (un año de referencia cada una), con buscador |

La página tiene:

- **Para qué sirve:** aplicaciones del catálogo (política pública, investigación, docencia, periodismo y sociedad civil, sector privado, gestión de datos) y cómo leerlo.
- **Mapa de cobertura:** cada familia por año, con el color de su periodicidad. Se despliegan las series de una familia o de todas a la vez.
- **Desde el año:** oculta las bases cuya última edición es anterior al año elegido, para centrarse en lo reciente. El año se puede compartir en el enlace, por ejemplo `index.html#desde-2018`.
- **Explorador:** familia › serie › año › periodo. Muestra la ficha de la familia (qué mide, unidades, cobertura, periodicidad, advertencias y aplicaciones de esa familia), los documentos del periodo (ficha técnica, cuestionarios, diccionarios) y la tabla de módulos.
- **Buscador de variables:** por nombre o descripción (por ejemplo, «hemoglobina» o «P511A»), lleva al módulo donde está la variable.

## Para qué sirve

- **Política pública:** saber qué indicadores tienen series continuas y comparables, desde cuándo y con qué cortes de metodología, antes de diseñar una evaluación o una línea de base.
- **Investigación:** ubicar en qué encuesta, módulo y año está una variable, y si permite seguimiento en el tiempo (panel) o comparaciones regionales.
- **Docencia:** elegir casos con datos peruanos reales, con la unidad estadística y el número de registros a la vista.
- **Periodismo de datos y sociedad civil:** encontrar la fuente oficial y descargarla directamente del INEI.
- **Sector privado:** dimensionar mercados (gasto de hogares, empleo por ciudad, empresas por sector) con fuentes oficiales.
- **Gestión de datos:** ver la cobertura y los vacíos del sistema estadístico: temas con una sola edición o series discontinuadas.

## Cómo verla

La página lee `catalogo.json` y `vars/*.json`, así que necesita un servidor: **no funciona con doble clic** sobre `index.html`.

- **En GitHub Pages:** en el repositorio, *Settings › Pages › Build and deployment › Source: Deploy from a branch*, rama `main`, carpeta `/ (root)`. A los pocos minutos queda en `https://dbaldeonm.github.io/microdatos-inei/`.
- **En tu computadora:** en la carpeta del repositorio, `python -m http.server 8000` y abrir `http://localhost:8000`.

## Estructura del repositorio

```
index.html                  la página
catalogo.json               catálogo que lee la página (lo genera scripts/construir.py)
vars/<serie>.json           diccionarios de variables por serie (lo genera scripts/construir.py)
datos/catalogo_portal.json  lectura del portal del INEI (encuestas, años, periodos, módulos, documentos)
datos/indice_variables.json.gz   variables leídas con actualizar.py --variables (aparece después de usarlo)
datos/cambios_<fecha>.md    resumen de lo nuevo en cada actualización
scripts/familias.json       familias, series, fichas y aplicaciones (se edita a mano)
scripts/construir.py        arma catalogo.json y vars/ a partir de datos/ y familias.json
scripts/actualizar.py       vuelve a leer el portal y reconstruye todo
requirements.txt            dependencias de Python
PROMPT_ACTUALIZAR.md        prompt para pedirle a Claude la actualización anual
```

## Cómo actualizar

Requiere Python 3.9 o más y conexión al portal del INEI.

```bash
pip install -r requirements.txt
python scripts/actualizar.py              # lee el portal y reconstruye (20 a 40 minutos)
python scripts/actualizar.py --variables  # además lee las variables del año más reciente (lento: descarga los módulos uno a uno)
python scripts/actualizar.py --solo-construir   # solo reconstruye, sin leer el portal
```

Después de actualizar:

1. Revisa `datos/cambios_<fecha>.md`: lista las encuestas y periodos nuevos.
2. Si aparecen **encuestas nuevas**, quedan en la familia «Otras». Agrégalas a `scripts/familias.json` (en la familia que corresponda, con un `patron` que reconozca su nombre del portal) y vuelve a correr `python scripts/actualizar.py --solo-construir`.
3. Revisa la página en local y sube los cambios a GitHub.

Para hacerlo con Claude, usa el prompt de [`PROMPT_ACTUALIZAR.md`](PROMPT_ACTUALIZAR.md).

## Fuentes y créditos

- Datos: Instituto Nacional de Estadística e Informática (INEI), portal de microdatos. Los archivos se descargan siempre desde el INEI; este repositorio solo guarda el índice.
- La lectura del portal y el índice base de variables usan el paquete [inei-microdatos](https://github.com/fiorellarmartins/inei-microdatos) (Fiorella Ramirez, licencia MIT).
- Lectura actual: catálogo del portal del 19-may-2026, completado con lecturas del 30-nov y 2-dic-2026.

## Limitaciones

- La **unidad estadística** de cada módulo se infiere de sus columnas de identificación; confírmala en el diccionario del INEI.
- Los módulos que el INEI publica **sin diccionario** toman su unidad y su número de variables del mismo módulo en el periodo anterior más cercano.
- Los **diccionarios** son de un año de referencia por serie; la estructura suele repetirse entre años, pero puede cambiar.
- Las **fichas** de cada familia (qué mide, unidades, cobertura y aplicaciones) son un resumen propio; ante dudas, manda la ficha técnica del INEI.
