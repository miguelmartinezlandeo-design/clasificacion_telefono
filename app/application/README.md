# Auditoría de DTO y excepciones de Application

Este documento describe los dos archivos de la capa Application solicitados: `dto.py` y `exceptions.py`. Los Ports y casos de uso tienen sus guías propias en las subcarpetas correspondientes.

## `dto.py` — objetos de transferencia

### Función

`dto.py` define los Data Transfer Objects (DTO) que llevan datos entre casos de uso y adaptadores. Agrupa estructuras de entrada y salida para que esas capas puedan comunicarse con campos explícitos y tipos claros.

Los DTO transportan datos; no implementan consultas, guardado en base de datos, inferencia ni reglas de negocio. Por eso se mantienen en Application. Cuando un valor debe cumplir una regla del negocio, el DTO puede contener el objeto de valor o entidad Domain correspondiente en lugar de recrear esa regla.

### Por qué utiliza estos recursos de Python

- **`@dataclass(frozen=True)`:** genera código repetitivo de inicialización y comparación, y evita modificar accidentalmente el DTO después de crearlo.
- **Anotaciones de tipos:** describen lo que espera cada campo, como `str`, `datetime`, `tuple` o `RiskProbability`, y ayudan al lector y a las herramientas de análisis.
- **`| None`:** indica campos opcionales, por ejemplo una ficha incompleta durante una importación o un riesgo aún no calculado.
- **`tuple`:** representa colecciones que no se modifican desde el DTO.
- **`Literal` en los criterios de búsqueda:** restringe los nombres de campo a las seis opciones admitidas por la búsqueda actual.
- **Tipos Domain:** reutiliza `Customer`, `ServiceSnapshot`, `Prediction`, `AnalysisRun`, `CustomerStatus`, `RiskLevel` y `RiskProbability`, para mantener un único significado para los conceptos y valores de negocio.

### DTO definidos en el archivo

#### Datos de entrada y análisis

- **`ServiceFeaturesDTO`:** contiene exactamente las 14 variables de servicio que recibe el modelo. Mantiene esos datos separados del nombre, teléfono, correo y demás información personal.
- **`CustomerProfileDTO`:** transporta los datos personales, estado y fecha de baja de una ficha. Sus campos personales son opcionales para poder representar filas importadas con identidad incompleta; los casos de uso y adaptadores deciden si se pueden guardar.
- **`CustomerAnalysisInputDTO`:** reúne el número de fila, el perfil y las variables de servicio para una fila que se analizará.
- **`ParsedCustomerFileDTO`:** representa el origen y las filas normalizadas que produjo un lector de archivos.
- **`AnalyzeCustomersDTO`:** representa una solicitud de análisis por lote, con su origen, filas y opción de confirmar coincidencias.
- **`PreviewRiskRequestDTO`:** identifica al cliente y reúne el estado propuesto con sus variables de servicio para previsualizar un riesgo.
- **`PredictorMetadataDTO`:** transporta el nombre del artefacto predictivo y la versión de Scikit-learn.

#### Búsqueda y resumen

- **`CustomerSearchCriteriaDTO`:** contiene el campo elegido y el texto de búsqueda. Los valores admitidos son teléfono, correo, nombre, apellido, número externo y nombre completo.
- **`CustomerSearchItemDTO`:** reúne una ficha con la captura más reciente y su riesgo vigente, cuando estos existen.
- **`RiskCountDTO`:** representa el número y porcentaje de clientes de un `RiskLevel`.
- **`CustomerSummaryDTO`:** contiene contadores generales, promedio de probabilidad y distribución de riesgo vigente.
- **`CustomerSearchResultDTO`:** reúne los criterios usados, las coincidencias y las métricas calculadas para ese grupo.

#### Resultado de análisis e historial

- **`CustomerRiskResultDTO`:** enlaza una fila del lote con su probabilidad, nivel y, si se guardó, el identificador de cliente.
- **`RiskAssessmentDTO`:** resultado común de PreviewRisk y RecalculateRisk. Puede contener probabilidad y nivel, o ambos vacíos cuando no hay riesgo. Los identificadores de análisis y captura son opcionales.
- **`AnalysisResultDTO`:** resume una ejecución: distribución, promedio, altas/actualizaciones, capturas y predicciones guardadas, filas temporales y otros contadores del proceso.
- **`PredictionHistoryItemDTO`:** combina una predicción con la fecha de captura y la ejecución del análisis que la generó.
- **`CustomerDetailDTO`:** lleva ficha, capturas e historial para la vista de detalle. El historial es una tupla vacía por defecto para que el adaptador de clientes pueda construir la parte de ficha/capturas y el caso de uso agregar después la historia obtenida del repositorio de análisis.

### Cómo se conecta

Los Ports especifican qué DTO reciben o devuelven. Por ejemplo, `CustomerRepository.search` recibe criterios y entrega resultados de cliente; `Predictor.validate_features` comprueba compatibilidad con el modelo y `Predictor.predict_many` recibe `ServiceFeaturesDTO`; los casos `SearchCustomers` y `GetCustomerDetail` componen esos datos para devolver un resultado de Application.

La dependencia va desde Application hacia Domain para reutilizar sus conceptos. Domain no importa `dto.py`: de esta forma el núcleo del negocio no queda acoplado a los formatos de transferencia de la aplicación.

## `exceptions.py` — errores de Application

### Función

Define `ApplicationError`, una base con código estable y un contexto opcional (`context`) para que el adaptador pueda interpretar el error sin analizar el texto del mensaje. Sus subclases representan situaciones que los casos de uso de Application pueden comunicar:

- **`CustomerNotFoundError`:** no existe la ficha solicitada; la usan los casos de detalle y gestión que requieren un cliente existente.
- **`InactiveCustomerError`:** una operación de recálculo requiere una ficha activa.
- **`ServiceSnapshotNotFoundError`:** no hay captura desde la cual obtener variables para recalcular.
- **`PredictionFailedError`:** el predictor no produjo un resultado válido.
- **`InvalidAnalysisInputError`:** los datos del análisis incumplen una validación de Application.
- **`AmbiguousCustomerMatchError`** y **`MatchConfirmationRequiredError`:** representan las dos respuestas distintas que la API actual da ante contactos ambiguos o coincidencias que necesitan confirmación.
- **`BatchAnalysisError`:** indica que un lote no se puede procesar de forma completa y segura; su contexto puede incluir filas relacionadas.

### Por qué hereda de `LookupError`

Cada subclase define un `code` y puede llevar datos concretos en `context`, como identificadores o números de fila. Esto conserva información útil para el adaptador sin hacer que los casos de uso dependan del formato HTTP.

Ninguna de estas excepciones hereda de `HTTPException` ni contiene un código HTTP. El adaptador web podrá convertirlas a las respuestas actuales cuando conectemos los casos de uso, mientras otras interfaces podrán manejarlas de otra manera. `DomainError` permanece como error del Domain y no se reemplaza ni se duplica.

## Resultado de la revisión

- `dto.py` concentra formatos de entrada y salida; las clases son simples e inmutables y sus nombres reflejan los datos que transportan.
- Los datos personales y las 14 variables predictivas están en DTO distintos, evitando enviarlos juntos al predictor por accidente.
- Los umbrales de riesgo no se implementan en los DTO: se reutiliza `RiskLevel` desde Domain.
- `exceptions.py` agrupa errores de Application con código/contexto, sin sustituir `DomainError` ni introducir HTTP.
- Estos archivos no acceden a SQLite, archivos, Pandas, Scikit-learn ni Joblib.
