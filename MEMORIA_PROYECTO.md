# Memoria del proyecto ClienteAlerta

Última actualización: 23 de diciembre de 2026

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

## Estado de Clean Architecture — Fases 0 a 8 (completado e integrado)

### Fases 0 a 2 — Domain, Application e Infrastructure

- **Domain (`app/domain/`)**: `Customer`, `ServiceSnapshot`, `AnalysisRun`, `Prediction`, `CustomerStatus`, `RiskProbability`, `RiskLevel` (`<0.30` bajo, `0.30–0.70` medio, `>0.70` alto) y `DomainError`, sin dependencias externas. `ServiceSnapshot` solo valida que `state` sea texto no vacío.
- **Application (`app/application/`)**: DTO en `dto.py`, excepciones en `exceptions.py`, 5 Ports (`CustomerRepository`, `AnalysisRepository`, `Predictor`, `TabularFileReader`, `UnitOfWork`) y 10 casos de uso agrupados en:
  - `customer_queries/`: `GetCustomerSummary`, `SearchCustomers`, `GetCustomerDetail` y `ListCustomersByRisk`.
  - `customer_analysis/`: `AnalyzeCustomers`, `PreviewRisk` y `RecalculateRisk` (con prevalidación completa antes de predecir o abrir transacción).
  - `customer_management/`: `UpdateCustomer`, `ChangeCustomerStatus` y `DeleteCustomer`.
- **Infrastructure (`app/infrastructure/`)**: `SQLiteUnitOfWork`, `CustomerSQLiteRepository`, `AnalysisSQLiteRepository`, `SklearnPredictor` (consulta categorías en el `OneHotEncoder` del pipeline cargado) y `PandasTabularFileReader`.

### Fases 3 a 8 — Capa Presentation e integración con FastAPI

- **Presentation (`app/presentation/`)**:
  - `dependencies.py`: Composition Root (`PresentationContainer`, `init_presentation`) inicializado una sola vez en `lifespan`. Comparte `SklearnPredictor` y `PandasTabularFileReader` entre peticiones y crea un `SQLiteUnitOfWork` independiente por petición.
  - `error_handlers.py`: traduce `DomainError`, `PredictorInputError` y `ApplicationError` a respuestas HTTP (`400`, `404`, `409`, `500`, `503`).
  - `presenters.py`: adapta DTOs al formato JSON del frontend (`risk_score` 0–100 y niveles `"alto"`, `"medio"`, `"bajo"`).
- **Rutas migradas en `app/main.py`**:
  - Consultas (`GET`): `/api/demo`, `/api/customers`, `/api/customers/search`, `/api/customers/{customer_id}`.
  - Gestión (`PUT`, `PATCH`, `DELETE`): `/api/customers/{customer_id}`, `/api/customers/{customer_id}/status`, `/api/customers/{customer_id}`.
  - Análisis (`POST`): `/api/customers/{customer_id}/preview`, `/api/customers/{customer_id}/recalculate`, `/api/analyze/manual`, `/api/analyze/manual-batch`, `/api/analyze/file`.
  - Utilitarias/estáticas conservadas: `/api/health` y `/api/model-info` (leen el estado del modelo desde `PresentationContainer`), `/api/sample`, `/api/template`, `/`, `/analisis`, `/estadisticas`.
- **Limpieza y carga única del modelo**: retirado el código SQLite/CSV antiguo sin uso de `app/main.py` y eliminada la carga duplicada de `joblib.load` al importar `main.py`; el artefacto `random_forest_churn.joblib` se carga una única vez en `lifespan` mediante `SklearnPredictor`.
- **Verificación actual**: suite completa `python -m pytest -v` con **280 pruebas aprobadas y 0 fallidas**, comprobación de arranque de FastAPI sobre SQLite temporal y `git diff --check` correcto. Las pruebas no modifican `app/data/clientealerta_demo.db`.

### Estado y punto de partida para la próxima sesión

- Antes de continuar, leer `MEMORIA_PROYECTO.md`, `INIT.md` y, según el tema, las guías `app/domain/README.md`, `app/application/README.md`, `app/application/ports/README.md` y `app/application/use_cases/README.md`.
- La referencia actual de pruebas es la suite completa de **280 pruebas aprobadas**. Las pruebas de escritura usan bases SQLite temporales y no deben tocar la base real.
- Clean Architecture está integrada de extremo a extremo en FastAPI. Cualquier trabajo futuro es opcional (por ejemplo: revisar archivos no trackeados en `tools/` o `.opencode/plugins/saludo/`, migrar `test_main_rules.py` si se desea retirar los últimos helpers antiguos de `main.py`, o preparar commits).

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

- Arquitectura Clean Architecture integrada y verificada (**280 pruebas aprobadas**).
- Mantener Domain y Application independientes de infraestructura y conservar las 280 pruebas como referencia.
- Decidir en próximas sesiones si se hace limpieza de archivos no trackeados, migración de `test_main_rules.py` o commits en Git.
- La carga visual del frontend es un tema separado si el usuario lo retoma.

## Ejecutar en Ubuntu/WSL

Desde la carpeta del proyecto:

1. Activar el entorno virtual con source .venv/bin/activate.
2. Instalar dependencias si hace falta: python -m pip install -r app/requirements.txt.
3. Iniciar el servidor local:
   uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
4. Abrir http://127.0.0.1:8000.

## Límite del prototipo

Mantenerlo local y usar datos ficticios en esta demo. Antes de desplegar públicamente o cargar información real, habrá que añadir autenticación y controles de acceso, además de validar el modelo con datos de la compañía.
