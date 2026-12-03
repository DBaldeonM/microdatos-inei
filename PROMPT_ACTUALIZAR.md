# Prompt para actualizar el catálogo

Copia el texto del recuadro en Claude (Cowork o Claude Code), con la carpeta de este repositorio conectada.

```text
Actualiza el catálogo de microdatos del INEI de este repositorio (carpeta conectada). Lee primero README.md.

1. Instala las dependencias (pip install -r requirements.txt) y corre:
   python scripts/actualizar.py
   Si el entorno no llega a proyectos.inei.gob.pe, córrelo en mi computadora; si tampoco se puede,
   dime qué bloquea la conexión y detente.
2. Lee datos/cambios_<fecha>.md y resúmeme en pocas líneas qué hay de nuevo (encuestas, años y periodos).
3. Si hay encuestas nuevas en la familia «Otras», propón en qué familia de scripts/familias.json va cada una
   (o si conviene una familia nueva), con su nombre corto, tipo (Principal, Histórica, Panel, Censo, Registro,
   Derivada, Especializada o Módulo especial) y un patrón que reconozca su nombre en el portal. Espera mi
   visto bueno, agrégalas y corre python scripts/actualizar.py --solo-construir.
4. Corre python scripts/registros.py (lee el número de registros y de variables de los módulos nuevos, unos segundos por módulo)
   y luego python scripts/actualizar.py --solo-construir.
   Pregúntame si quiero actualizar también los diccionarios de variables (python scripts/actualizar.py --variables).
   Avísame que descarga los módulos uno a uno y puede tardar horas.
5. Revisa que las fichas de scripts/familias.json sigan siendo ciertas (periodicidad, años, coberturas) y
   propón cambios solo donde los datos nuevos los contradigan.
   construir.py imprime cuántos módulos tienen unidad revisada, inferida o por confirmar: para los módulos
   nuevos sin unidad revisada, propón reglas en scripts/unidades.json (unidad y población, contrastadas con el
   cuestionario o el diccionario). Si una encuesta cambió de diseño, actualiza su texto en scripts/cobertura.json
   citando la ficha técnica del año. Espera mi visto bueno antes de cambiar esos archivos.
6. Abre la página con python -m http.server y comprueba que cargue sin errores: mapa, «Desde el año»,
   «Desplegar todas las familias», explorador y buscador de variables.
7. No borres datos/catalogo_portal_anterior.json hasta que yo revise. Al final dime qué archivos cambiaron
   y el mensaje de commit que sugieres. No hagas commit ni push sin mi permiso.

Autor del proyecto: Dante Baldeon Molleda, Principal Data Scientist. Mantén esa autoría en la página y en el README.
```
