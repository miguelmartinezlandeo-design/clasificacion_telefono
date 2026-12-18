# Memoria del proyecto ClienteAlerta

Última actualización: 18 de diciembre de 2026

Este archivo sirve para retomar el proyecto en futuras conversaciones de Codex. Antes de continuar, leer este documento y el INIT.md.

## Ubicación y contexto

- Carpeta del proyecto en Ubuntu/WSL: /mnt/e/Data Science/clasificacion
- La carpeta corresponde a la unidad E: de Windows.
- El usuario desarrolla el proyecto en Ubuntu sobre WSL.
- La aplicación es una demo local. No hay usuarios, contraseñas ni autenticación.
- Mantener la interfaz moderna y el diseño actual, sin rehacerlo innecesariamente.
- Código sencillo de leer. Todo comentario nuevo en el código debe estar escrito en español.

## Qué hace el proyecto

ClienteAlerta es una aplicación web para una demostración de riesgo general de abandono de clientes de telefonía. Usa el pipeline Random Forest serializado en random_forest_churn.joblib.

El modelo recibe 14 variables de servicio. Los datos personales no se envían al modelo. Los umbrales definitivos son bajo <30 %, medio 30–70 % (ambos incluidos) y alto >70 %, con cortes 0.30 y 0.70. El modelo no predice en qué semana o mes ocurrirá una baja.

## Estado de Clean Architecture — Fase 1

- Fase 0 creó la suite inicial de referencia con pytest. La base de datos real no se utiliza en pruebas de escritura.
- Fase 1 creó `app/domain/` de forma independiente, sin conectarlo todavía con `main.py` ni con FastAPI.
- Entidades: `Customer`, `ServiceSnapshot`, `AnalysisRun` y `Prediction`.
- Objetos de valor: `CustomerStatus`, `RiskProbability` y `RiskLevel`.
- Excepción: `DomainError`.
- `RiskLevel.from_probability` es el único clasificador de los umbrales. `AnalysisRun` acepta únicamente los cortes 0.30/0.70 y el horizonte `general`.
- `ServiceSnapshot` representa las 14 variables en el orden del contrato actual; no incluye datos personales.
- `Customer` mantiene coherencia entre `status` y `churn_date`, e incluye `risk_stale` como estado de vigencia de la puntuación.
- Los módulos del Domain solo usan tipos y bibliotecas estándar; no importan FastAPI, SQLite, Pandas, Scikit-learn ni Joblib.
- `tests/conftest.py` importa el backend de forma diferida para que `pytest -v tests/unit/domain` no cargue el modelo Random Forest ni acceda a SQLite.
- Verificación: 23 pruebas del Domain superadas; suite completa: 46 superadas, 0 fallidas. Las pruebas de integración escriben en bases temporales.
- En esta fase no se modificaron `app/main.py`, `app/database.py`, el `.joblib`, el esquema ni los datos SQLite, los endpoints o el frontend. No se hicieron commits, pushes ni merges.
- No se ha comenzado Application. El punto actual es detenerse después del Domain y esperar aprobación explícita antes de iniciar la siguiente fase.

## Estado actual de la aplicación

- Backend FastAPI en app/main.py.
- Interfaz de tres vistas: Inicio, Análisis de clientes y Estadísticas; app/static/index.html, app/static/app.js y app/static/styles.css.
- SQLite en app/data/clientealerta_demo.db, con customers, customer_snapshots, analysis_runs y predictions. La tabla customers incluye risk_stale para marcar fichas que necesitan un recálculo.
- La base contiene datos ficticios iniciales para la demo.
- La web ya está conectada con SQLite para crear/actualizar fichas, guardar capturas y conservar predicciones.
- El formulario manual pide nombre, apellidos, teléfono y correo; el número de cliente externo es opcional. Los campos del servicio usados por el modelo se envían en el mismo formulario.
- Se puede importar CSV o Excel. La plantilla Excel en español se descarga desde /api/template y se aceptan encabezados de modelo en español e inglés.
- Filas de archivo con identidad incompleta pueden analizarse temporalmente, pero no se guardan como fichas.
- Si faltan los datos personales, no se crea una ficha persistente. El número de cliente externo puede faltar; el ID interno se genera automáticamente.
- Las bajas se pueden guardar con fecha, pero no reciben una predicción activa.
- Si el teléfono o correo coincide con una ficha existente, la interfaz pide confirmación antes de actualizarla.
- La importación se cancela completa si hay valores inválidos del modelo o números de cliente externo duplicados; no debe haber escrituras parciales.
- El resumen general usa la predicción vigente más reciente de cada cliente activo. Las estadísticas permiten abrir los niveles de riesgo y buscar clientes por varios campos; el resultado agrupado incluye métricas y fichas con contacto, estado y riesgo.
- El servidor fue iniciado en localhost durante la sesión, en http://127.0.0.1:8000. Una sesión futura puede requerir volver a iniciarlo.

## Archivos importantes

- app/main.py: API, inferencia, importación, persistencia SQLite y rutas para fichas.
- app/database.py: esquema de SQLite y carga inicial de datos sintéticos.
- app/static/app.js: navegación, formulario, importación, estadísticas y lista/detalle.
- app/static/styles.css: diseño y estilos.
- app/data/clientealerta_demo.db: base SQLite local, excluida de Git.
- app/data/clientes_prueba_modelo.csv: datos de ejemplo para el pipeline.
- random_forest_churn.joblib: modelo existente.
- INIT.md: alcance y decisiones funcionales.
- README_APP.md: instalación y uso local.
- MEMORIA_PROYECTO.md: este resumen para retomar el trabajo.

## Búsqueda y CRUD: requisitos e implementación actual

Se acordaron e implementaron estos flujos en la vista de Estadísticas, conservando el diseño de tres vistas:

### Búsqueda y métricas

- Selector por teléfono, correo, nombre, apellido, número de cliente externo o nombre completo.
- Coincidencia parcial; la búsqueda normaliza acentos y mayúsculas. Para teléfono ignora separadores.
- Búsqueda con un cliente muestra puntuación, nivel y fecha de cálculo; varios resultados muestran métricas grupales.
- En el grupo se muestran coincidencias, activos, bajas, número con puntuación, media y conteo/porcentaje de riesgo alto, medio y bajo.
- El cálculo grupal considera solo clientes activos con puntuación vigente y usa la última predicción de cada cliente una sola vez. Las bajas se cuentan aparte.
- Cada resultado muestra nombre, número externo o ID interno, teléfono, correo, estado, puntuación y fecha. Los clientes se ordenan con mayor riesgo primero; los que no tienen riesgo vigente van después.
- El buscador se encuentra en la página Estadísticas. Las barras por nivel también abren la lista de clientes de ese nivel.

### Modificación

- Cada resultado tiene el botón Modificar. La ficha se expande en la lista, con datos personales, número externo, variables del modelo, estado y fecha de baja.
- Al cambiar los datos del modelo, el frontend pide una vista previa a /api/customers/{id}/preview; esa ruta no guarda.
- Guardar usa PUT /api/customers/{id}. Si cambiaron variables del modelo, crea otra captura y una predicción, y conserva las anteriores. Si solo cambió el perfil, no crea una captura duplicada.
- Marcar como baja exige fecha. Una baja no recibe riesgo vigente.
- Reactivar cambia el estado y marca risk_stale; no reutiliza la puntuación vieja. La ficha ofrece Recalcular riesgo por separado.
- Las validaciones impiden duplicar teléfono, correo o número de cliente al editar. Comparación: teléfono solo dígitos, correo sin distinguir mayúsculas y número externo en mayúsculas después de recortar espacios.
- Después de modificar, la lista y el resumen global se vuelven a cargar.

### Eliminación

- Cada ficha tiene Eliminar, con dos confirmaciones.
- El borrado definitivo usa DELETE /api/customers/{id}; las capturas y predicciones dependientes se eliminan por cascada.
- Al terminar se actualizan el resumen y los resultados de búsqueda.

## Próximos pasos

- Esperar aprobación explícita del usuario antes de comenzar la Fase 2 (Application).
- Mantener el Domain independiente durante las próximas fases y conservar las 46 pruebas como referencia.
- La carga visual del frontend en navegador no se volvió a validar en la Fase 1; tratarla como una revisión aparte si el usuario la retoma.

## Ejecutar en Ubuntu/WSL

Desde la carpeta del proyecto:

1. Activar el entorno virtual con source .venv/bin/activate.
2. Instalar dependencias si hace falta: python -m pip install -r app/requirements.txt.
3. Iniciar el servidor local:
   uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
4. Abrir http://127.0.0.1:8000.

## Límite del prototipo

Mantenerlo local y usar datos ficticios en esta demo. Antes de desplegar públicamente o cargar información real, habrá que añadir autenticación y controles de acceso, además de validar el modelo con datos de la compañía.
