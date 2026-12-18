# Auditoría de los casos de uso de consulta

## Qué es un caso de uso

Un caso de uso coordina una acción de la aplicación. Recibe dependencias por el constructor, invoca Ports y devuelve DTO o entidades/valores del Domain. No maneja HTTP, SQL ni detalles del navegador.

En esta carpeta existen tres casos de consulta. No se documentan aquí los DTO, excepciones ni Ports; se explican solo cuando ayudan a entender cómo se conecta cada archivo.

## Archivos

### `__init__.py`

Marca el paquete de casos de uso y reexporta `GetCustomerDetail`, `GetCustomerSummary` y `SearchCustomers` mediante `__all__`. Esto permite importarlos desde `app.application.use_cases` sin repetir la ruta interna de cada módulo. No ejecuta consultas ni contiene reglas de negocio.

### `get_customer_summary.py` — `GetCustomerSummary`

Entrega el resumen vigente general de la cartera. Su constructor recibe `AnalysisRepository`; `execute()` llama a `get_current_summary()` y devuelve `CustomerSummaryDTO`.

El caso delega en el Port la consulta y las métricas vigentes, en vez de escribir SQL o duplicar cómo se define el resumen. No necesita parámetros porque es un resumen general, no uno de una ejecución concreta.

**Pruebas relevantes:** en `tests/unit/application/test_query_use_cases.py` se comprueba que conserva contadores y métricas del Port y que acepta un resultado vacío con valores en cero.

**Punto de integración:** `GetCustomerSummary` asume que el adaptador de `get_current_summary()` representa una cartera vacía con un `CustomerSummaryDTO` válido. La ruta HTTP anterior devolvía un error al no haber fichas, por lo que habrá que decidir cómo traducir o actualizar ese caso al conectar Application con la API.

### `search_customers.py` — `SearchCustomers`

Busca clientes con los criterios que ya existen: teléfono, correo, nombre, apellido, número externo o nombre completo. `execute(criteria)` recibe `CustomerSearchCriteriaDTO`, reenvía ese mismo criterio a `CustomerRepository.search()` y devuelve `CustomerSearchResultDTO`.

Además de las fichas, construye las métricas grupales que presenta la búsqueda actual:

- total de coincidencias, clientes activos y dados de baja;
- activos con puntuación vigente y activos sin ella;
- promedio de probabilidad entre activos puntuados;
- conteo y porcentaje por nivel de riesgo.

Las bajas y los activos sin puntuación no entran al promedio ni a la distribución de riesgos. El caso usa `CustomerStatus` para distinguir activos y toma el `RiskLevel` que ya viene en cada resultado. No crea una segunda regla de clasificación. El promedio se redondea a tres decimales en escala 0–1, equivalente a una décima de porcentaje en la interfaz actual. Si no hay activos puntuados, el promedio y porcentajes quedan en cero.

El constructor recibe `CustomerRepository` para facilitar pruebas con dobles y evitar acoplar la clase a la persistencia real.

**Pruebas relevantes:** se prueba que transmite el filtro, calcula métricas de un grupo mixto y devuelve métricas en cero cuando no hay coincidencias.

**Punto de integración:** la coincidencia parcial y la normalización (acentos, mayúsculas y separadores telefónicos) están a cargo de la implementación de `CustomerRepository.search()`. El código actual de API también ordena por riesgo descendente y nombre; ese orden no lo aplica este caso ni está formalizado en el contrato del Port.

### `get_customer_detail.py` — `GetCustomerDetail`

Recupera el detalle histórico de un cliente. El constructor recibe `CustomerRepository` y `AnalysisRepository`. `execute(customer_id)` primero solicita `get_detail()` para obtener ficha y capturas. Si no existe la ficha, lanza `CustomerNotFoundError` y no consulta el historial. Si existe, pide `get_customer_history()` y devuelve una copia inmutable de `CustomerDetailDTO` con el historial agregado mediante `dataclasses.replace`.

Los elementos históricos conservan las relaciones entre `Prediction`, `ServiceSnapshot` y `AnalysisRun` mediante sus identificadores y la fecha de captura. Así, el detalle puede presentar qué predicción perteneció a qué captura y ejecución sin construir consultas SQL en Application.

El error `CustomerNotFoundError` pertenece a Application y no conoce códigos HTTP. Cuando se conecte con FastAPI, la capa de entrada podrá traducirlo a la respuesta correspondiente.

**Pruebas relevantes:** se verifica la ficha, las capturas, el enlace entre IDs de predicción/captura/ejecución y el error para un identificador inexistente.

## Conexiones de estos tres casos

```text
GetCustomerSummary ──> AnalysisRepository ──> CustomerSummaryDTO

SearchCustomers ─────> CustomerRepository ──> CustomerSearchItemDTO
       │                                       │
       └───────────────────────────────────────┴──> CustomerSearchResultDTO

GetCustomerDetail ───> CustomerRepository ──> ficha + capturas
       └─────────────> AnalysisRepository ──> historial de predicciones
                                               │
                                               └──> CustomerDetailDTO
```

## Resultado de la revisión

- Los tres casos usan inyección por constructor y dependen de Ports, no de adaptadores concretos.
- Los módulos importan DTO, Ports, objetos de valor Domain y tipos estándar de Python.
- No importan FastAPI, SQLite, Pandas, Scikit-learn ni Joblib; no consultan SQL ni acceden a archivos.
- No ejecutan inferencia ni escrituras. La carpeta contiene solo consultas y composición de resultados.
- Sus pruebas unitarias usan repositorios falsos, por lo que no leen ni modifican la base de datos real.
