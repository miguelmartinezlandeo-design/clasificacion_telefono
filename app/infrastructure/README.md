# Auditoría de Infrastructure

## Qué hace esta capa

Infrastructure conecta los contratos de Application con tecnologías concretas. Aquí están las conexiones SQLite, los repositorios que consultan SQLite y el adaptador que carga el modelo Random Forest.

La dirección de uso es:

```text
Casos de uso de Application
          │ usan Ports
          ▼
Adaptadores de Infrastructure ──> SQLite / Random Forest
```

Domain y Application no necesitan importar estos adaptadores. A su vez, los adaptadores respetan los Ports existentes. Esto permite probarlos por separado y sustituir una tecnología sin mover las reglas del negocio.

## Estructura actual

```text
app/infrastructure/
├── __init__.py
├── README.md
├── database/
│   ├── __init__.py
│   ├── connection.py
│   ├── unit_of_work.py
│   └── repositories/
│       ├── __init__.py
│       ├── customer_sqlite_repository.py
│       └── analysis_sqlite_repository.py
├── files/
│   ├── __init__.py
│   └── pandas_tabular_file_reader.py
└── ml/
    ├── __init__.py
    └── sklearn_predictor.py
```

Los adaptadores de SQLite, Predictor y lectura CSV/Excel están implementados. Infrastructure todavía no está conectada a FastAPI: `main.py` conserva la implementación que usa actualmente la web.

## Archivos generales

### `__init__.py`

Marca `infrastructure` como paquete Python y explica su responsabilidad. No crea conexiones ni carga el modelo.

### `database/__init__.py`

Reexporta `open_sqlite_connection` y `SQLiteUnitOfWork`. Así se pueden importar desde `app.infrastructure.database` si resulta cómodo.

### `database/repositories/__init__.py`

Reexporta `CustomerSQLiteRepository` y `AnalysisSQLiteRepository`. No contiene lógica de consultas.

### `ml/__init__.py`

Reexporta `SklearnPredictor` desde `app.infrastructure.ml`.

## Conexión y transacciones SQLite

### `database/connection.py`

La función `open_sqlite_connection()` abre una conexión con `sqlite3`. Configura `sqlite3.Row`, para poder leer una columna por nombre (`row["email"]`), y activa claves foráneas con `PRAGMA foreign_keys = ON`.

La función **no crea tablas ni cambia el esquema**. Acepta una ruta de archivo o `":memory:"` para una base temporal en memoria.

### `database/unit_of_work.py` — `SQLiteUnitOfWork`

Una transacción agrupa escrituras para confirmarlas juntas o revertirlas juntas. `SQLiteUnitOfWork` implementa el Port `UnitOfWork` y es responsable de:

1. Abrir la conexión al entrar en `with`.
2. Ejecutar `BEGIN` para iniciar la transacción.
3. Crear `customers` y `analyses` con fábricas, pasándoles **la misma conexión**.
4. Confirmar con `commit()` o deshacer con `rollback()`.
5. Revertir cualquier escritura pendiente y cerrar la conexión al salir.

Por ejemplo, compartir la conexión hace que crear un cliente y guardar datos relacionados forme parte de una sola transacción:

```python
uow = SQLiteUnitOfWork(
    "app/data/clientealerta_demo.db",
    CustomerSQLiteRepository,
    AnalysisSQLiteRepository,
)

with uow as work:
    customer = work.customers.create(profile)
    work.analyses.create_run(analysis_run)
    work.commit()
```

Las fábricas evitan que el Unit of Work dependa de clases concretas por dentro; permiten entregarle las implementaciones desde fuera. Si el bloque termina sin llamar a `commit()`, los cambios pendientes se revierten.

## Repositorios SQLite

Los dos repositorios reciben una `sqlite3.Connection` en su constructor. No abren conexiones propias, así que las escrituras participan en la transacción que administra `SQLiteUnitOfWork`. Las consultas que reciben valores externos utilizan parámetros SQL, por ejemplo:

```sql
SELECT * FROM customers WHERE customer_id = ?
```

El valor se envía por separado a `execute()`. De este modo, SQLite lo trata como dato y no como parte de la consulta.

### `customer_sqlite_repository.py` — `CustomerSQLiteRepository`

Implementa el Port `CustomerRepository`:

- Busca clientes por ID, número externo y datos de contacto.
- Crea y actualiza fichas.
- Guarda capturas y recupera la más reciente.
- Busca por los seis criterios definidos en Application y lista por riesgo.
- Devuelve una ficha con sus capturas.
- Elimina fichas y deja que las claves foráneas del esquema existente apliquen las cascadas.

Las conversiones se agrupan en helpers para que una fila siempre se convierta de la misma manera:

- `_customer_from_row()` construye `Customer`, incluyendo `CustomerStatus`, fecha de baja y `risk_stale`.
- `_snapshot_from_row()` construye `ServiceSnapshot` con sus 14 campos.
- `_search_item_from_row()` arma `CustomerSearchItemDTO` con la captura más reciente y su riesgo cuando está vigente.

La búsqueda de riesgo vigente exige que el cliente esté activo, `risk_stale` sea falso y la predicción corresponda a la captura más reciente. El detalle devuelto por este repositorio contiene ficha y capturas. `GetCustomerDetail` agrega después el historial que obtiene de `AnalysisRepository`.

La consulta de clientes más reciente usa CTE y `ROW_NUMBER()` para escoger una captura y una predicción por cliente. Separa selección de datos históricos de la decisión sobre si una puntuación todavía es vigente.

### `analysis_sqlite_repository.py` — `AnalysisSQLiteRepository`

Implementa el Port `AnalysisRepository`:

- `create_run()` guarda los metadatos de un análisis y devuelve su ID.
- `save_predictions()` guarda predicciones enlazadas a ejecución y captura, y devuelve entidades con sus IDs.
- `get_run()` reconstruye una ejecución desde SQLite.
- `get_current_summary()` cuenta solo riesgos vigentes de clientes activos y no desactualizados.
- `get_run_summary()` resume las predicciones pertenecientes a una ejecución concreta. Es histórico: no cambia porque luego una ficha se dé de baja o su riesgo quede desactualizado.
- `get_customer_history()` usa `JOIN` entre `predictions`, `customer_snapshots` y `analysis_runs` para recuperar las relaciones históricas completas.

Ejemplo reducido de la consulta de historial:

```sql
SELECT p.*, s.captured_at, r.created_at
FROM predictions AS p
JOIN customer_snapshots AS s ON s.snapshot_id = p.snapshot_id
JOIN analysis_runs AS r ON r.analysis_id = p.analysis_id
WHERE s.customer_id = ?
```

El ID de cliente se pasa como parámetro. El repositorio reconstruye objetos de Domain (`Prediction`, `ServiceSnapshot` y `AnalysisRun`) y los reúne en `PredictionHistoryItemDTO`.

## Lector CSV y Excel

### `files/pandas_tabular_file_reader.py` — `PandasTabularFileReader`

Implementa el Port `TabularFileReader`. Recibe los bytes y el nombre del archivo, usa `BytesIO` para que Pandas lea CSV o Excel sin guardar el archivo en disco y devuelve `ParsedCustomerFileDTO` con las filas en su orden original. Normaliza encabezados a los nombres de entrada que espera Application y reporta errores de extensión, contenido o columnas.

El lector no decide si una ficha se puede guardar, si hay duplicados ni qué riesgo tiene. Esas validaciones pertenecen a Application y Domain. Las pruebas generan archivos pequeños en memoria y no usan datos reales.

## Adaptador Random Forest

### `ml/sklearn_predictor.py` — `SklearnPredictor`

Implementa el Port `Predictor`. Joblib carga el pipeline que ya está guardado en `random_forest_churn.joblib`; no se entrena ni modifica ningún modelo. `metadata` informa el nombre del archivo y la versión instalada de Scikit-learn.

`predict_many()` transforma los DTO de servicio en un `DataFrame` con las 14 columnas y el orden establecido en Domain. No recibe perfiles ni datos personales. Después llama a `predict_proba()`.

`predict_proba()` devuelve una fila por cliente y una columna por clase, en el orden de `model.classes_`. El adaptador localiza la columna cuya clase es `1` —abandono— y convierte cada valor a `RiskProbability`. Los niveles bajo, medio y alto no se calculan aquí: esa regla pertenece a `RiskLevel` de Domain. Un lote vacío devuelve `()` sin invocar el modelo.

`validate_features()` comprueba categorías de servicio sin llamar al modelo. Para `state`, busca el `OneHotEncoder` ajustado dentro del pipeline y consulta `categories_` en la posición correspondiente a esa columna. No mantiene una lista propia de estados. Si el encoder no se puede identificar de forma única, la carga falla explícitamente para evitar una validación aproximada.

Se puede usar directamente así:

```python
predictor = SklearnPredictor()
predictor.validate_features(service_a)  # comprueba compatibilidad sin predecir
probabilities = predictor.predict_many((service_a, service_b))
```

Las excepciones de carga y predicción se convierten en `RuntimeError` con la causa original asociada. Una probabilidad inválida se rechaza mediante `RiskProbability`.

## Por qué se usa `@staticmethod`

`@staticmethod` marca una función que está agrupada dentro de una clase, pero no necesita acceder a la instancia (`self`) ni a la clase (`cls`). Se usa en helpers que dependen solo de los argumentos recibidos, por ejemplo convertir una fila SQLite a entidad o normalizar un teléfono.

En `CustomerSQLiteRepository`, `_customer_from_row()` y `_snapshot_from_row()` solo necesitan la fila. `_normalize_phone()`, `_normalize_email()` y `_normalize_search()` solo necesitan el texto. En `AnalysisSQLiteRepository`, los helpers de conversión y resumen solo trabajan con los datos que reciben. En `SklearnPredictor`, `_features_frame()` usa la secuencia de DTO y las constantes del módulo.

Así no se pasa una instancia innecesaria. Si un método necesita leer `self._connection` o `self._model`, se deja como método normal. Si necesitara operar con la clase mediante `cls`, sería candidato a `@classmethod`.

## Pruebas

Las pruebas están en `tests/unit/infrastructure/`:

- `database/test_sqlite_unit_of_work.py`: apertura, cierre, commit, rollback y conexión compartida.
- `database/test_customer_sqlite_repository.py`: métodos de clientes, capturas, búsquedas, riesgo, detalle y cascadas.
- `database/test_analysis_sqlite_repository.py`: ejecuciones, predicciones, resumen vigente e histórico, historial y rollback.
- `files/test_pandas_tabular_file_reader.py`: lectura CSV y Excel desde memoria, encabezados, errores y orden de filas.
- `ml/test_sklearn_predictor.py`: pruebas con modelo falso y una prueba de integración que carga el artefacto existente.

Las pruebas SQLite usan archivos temporales y una copia del esquema actual. No escriben en `app/data/clientealerta_demo.db`.

Desde la raíz del proyecto en Ubuntu/WSL:

```bash
source .venv/bin/activate
python -m pytest -v tests/unit/infrastructure
python -m pytest -v
git diff --check
```

En la última verificación del proyecto tras separar las categorías del modelo de las reglas de Domain, la suite completa tuvo **212 pruebas aprobadas y 0 fallidas**.

## Límites actuales

- Estos adaptadores no están conectados a FastAPI. `main.py` sigue atendiendo la aplicación actual por su implementación existente.
- `database.py` mantiene el esquema y la inicialización de la base; Infrastructure no crea tablas ni cambia ese archivo.
