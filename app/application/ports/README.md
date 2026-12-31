# Auditoría de los Ports de Application

## Qué es un Port

Un Port es un contrato: indica qué operación necesita Application y qué forma de datos espera, sin imponer cómo se realiza. En estos archivos los contratos se expresan con `typing.Protocol`. Una implementación puede cumplirlos por estructura, es decir, ofreciendo los métodos y tipos esperados, sin heredar de estas clases.

Los Ports conectan los casos de uso con adaptadores externos. Más adelante, por ejemplo, un adaptador SQLite puede implementar los repositorios y un adaptador del pipeline puede implementar `Predictor`. Los casos de uso dependen de estos contratos, no de esas tecnologías concretas.

En esta carpeta hay contratos, no implementaciones SQLite ni conexiones a la web. Los casos de consulta usan `AnalysisRepository` y `CustomerRepository`; los flujos de análisis y gestión usan también `Predictor` y `UnitOfWork`. `TabularFileReader` define el contrato de lectura normalizada para adaptadores de entrada. Ningún Port implementa por sí solo esas operaciones.

## Archivos

### `__init__.py`

Marca `ports` como subpaquete y explica que contiene contratos para adaptadores externos. No reexporta los Ports ni añade comportamiento.

### `customer_repository.py` — `CustomerRepository`

Contrato de lectura y escritura de fichas de clientes y capturas de servicio. Usa tipos estándar (`datetime`, `Sequence`), DTO de Application (`CustomerProfileDTO`, criterios y resultados de búsqueda, variables del servicio) y conceptos Domain (`Customer`, `ServiceSnapshot`, `RiskLevel`).

Sus métodos se agrupan por responsabilidad:

- **Localizar fichas:** `get_by_id`, `find_by_company_number` y `find_by_contact`. La búsqueda por contacto devuelve una secuencia para que la aplicación pueda detectar coincidencias múltiples.
- **Mantener fichas:** `create`, `save` y `delete`.
- **Mantener capturas:** `add_snapshot` y `get_latest_snapshot`.
- **Consultar:** `search`, `list_by_risk` y `get_detail`.

`search` recibe `CustomerSearchCriteriaDTO` y devuelve fichas junto con la captura y el riesgo vigente disponibles. `get_detail` devuelve `CustomerDetailDTO` con ficha y capturas. El historial de predicciones se pide por separado a `AnalysisRepository`.

**Conexiones actuales:** `SearchCustomers` llama a `search`; `GetCustomerDetail` llama a `get_detail`. Los casos de análisis y gestión también usan las operaciones de creación, edición, capturas y borrado. La implementación concreta sigue perteneciendo a un adaptador.

**Observación de auditoría:** el buscador actual de la API admite coincidencias parciales, ignora diferencias de mayúsculas y acentos, y normaliza separadores al buscar teléfonos. La implementación futura del adaptador debe conservar ese comportamiento. La API también ordena resultados por puntuación descendente y luego por apellido/nombre; ese orden no está expresado en la documentación del método `search`, así que conviene fijarlo en el contrato antes de implementar el adaptador si se necesita garantizarlo.

### `analysis_repository.py` — `AnalysisRepository`

Contrato para persistir y consultar ejecuciones, predicciones y métricas:

- `create_run` guarda una ejecución `AnalysisRun`.
- `save_predictions` conserva predicciones `Prediction`.
- `get_run` localiza los metadatos de una ejecución.
- `get_current_summary` obtiene el resumen de puntuaciones vigentes.
- `get_run_summary` resume una ejecución concreta, si existe.
- `get_customer_history` devuelve objetos `PredictionHistoryItemDTO`, que mantienen enlazadas predicción, fecha de captura y ejecución.

Usa entidades Domain para las escrituras y DTO para transferir resúmenes e historial. `GetCustomerSummary` depende de `get_current_summary`; `GetCustomerDetail` usa `get_customer_history`; los casos de análisis usan las operaciones de creación de ejecuciones y guardado de predicciones.

**Observación de auditoría:** la API vigente cuenta como puntuados solo a clientes activos con puntuación vigente y calcula sus métricas con la última puntuación por cliente. El adaptador de este Port deberá respetar esa definición. La ruta web actual devuelve un error cuando no hay fichas; el caso de uso espera que el Port pueda entregar un resumen con ceros para una cartera vacía. Ese comportamiento debe resolverse en el adaptador/conexión sin cambiar las métricas de los casos normales.

### `predictor.py` — `Predictor`

Contrato de inferencia que evita que Application conozca Scikit-learn o Joblib. Su propiedad `metadata` devuelve `PredictorMetadataDTO` con el nombre del artefacto y la versión; `predict_many` recibe una secuencia de `ServiceFeaturesDTO` y devuelve una probabilidad `RiskProbability` por fila, en el mismo orden. Lo utilizan los casos `AnalyzeCustomers`, `PreviewRisk`, `RecalculateRisk` y la actualización de servicio cuando corresponde.

El DTO de entrada incluye las 14 variables del servicio, no la identidad del cliente. El adaptador futuro será responsable de convertirlas al orden y formato que exige el pipeline. Este Port aún no está conectado a los tres casos de consulta.

### `tabular_file_reader.py` — `TabularFileReader`

Contrato para convertir los bytes de un archivo y su nombre en `ParsedCustomerFileDTO`. Application recibe filas normalizadas sin depender de Pandas, OpenPyXL ni de detalles del formato CSV/Excel.

La lectura y validación específica del archivo pertenece a una implementación adaptadora. El Port no implementa lectura ni toca archivos. El caso `AnalyzeCustomers` recibe filas ya normalizadas; el adaptador de entrada puede usar este contrato para convertir CSV o Excel a esos datos.

### `unit_of_work.py` — `UnitOfWork`

Contrato que agrupa repositorios de clientes y análisis dentro de una transacción. Expone `customers` y `analyses`, permite abrir/cerrar un contexto con `__enter__`/`__exit__`, y ofrece `commit` y `rollback`.

Usa `Self` para indicar que el contexto devuelve la misma unidad de trabajo y tipos estándar para representar la excepción al salir. Así, un caso de uso que escriba varias fichas, capturas y predicciones podrá confirmar todas las operaciones juntas o revertirlas si ocurre un error. No selecciona ni importa SQLite; el adaptador concreto decidirá cómo hacer la transacción.

## Dependencias y flujo esperado

```text
Adaptador HTTP ──invoca──> Caso de uso
                              │
                              ├──> CustomerRepository ──> adaptador de persistencia
                              ├──> AnalysisRepository ──> adaptador de persistencia
                              ├──> Predictor ───────────> adaptador del modelo
                              ├──> TabularFileReader ───> adaptador CSV/Excel
                              └──> UnitOfWork ──────────> adaptador transaccional
```

Los Ports pueden importar `Protocol`, tipos estándar, DTO de Application y entidades/objetos de valor Domain. No deben importar FastAPI, SQLite, Pandas, Scikit-learn ni Joblib: esas dependencias pertenecen a los adaptadores concretos.

## Resultado de la revisión

- Los contratos están separados por tipo de operación y describen entradas y salidas con anotaciones de tipos.
- `runtime_checkable` permite comprobar estructuralmente algunos contratos, como hacen las pruebas con implementaciones falsas.
- No se encontraron dependencias directas de frameworks o infraestructura en los módulos de Ports.
- No hay adaptadores concretos en esta carpeta; por tanto, el comportamiento de base de datos, modelo y lectura de archivos aún no está implementado aquí.
- La búsqueda debe conservar normalización y orden actuales; el Port documenta la coincidencia parcial, pero no especifica todas esas reglas de presentación.
