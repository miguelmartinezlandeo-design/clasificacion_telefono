# Guía de los casos de uso de Application

## Qué hace esta carpeta

Un caso de uso coordina una acción de ClienteAlerta. Recibe dependencias por el constructor, utiliza Ports y devuelve DTO o entidades del Domain. No atiende HTTP, no ejecuta SQL y no accede directamente a SQLite ni a archivos.

Los casos están agrupados por función:

```text
use_cases/
├── customer_queries/    # resumen, búsqueda y ficha histórica
├── customer_analysis/   # análisis por lote, previsualización y recálculo
└── customer_management/ # actualización, cambio de estado y eliminación
```

### Consultas: `customer_queries/`

- `get_customer_summary.py` (`GetCustomerSummary`): obtiene los contadores y métricas generales mediante `AnalysisRepository.get_current_summary()`.
- `search_customers.py` (`SearchCustomers`): recibe `CustomerSearchCriteriaDTO`, busca con `CustomerRepository` y arma las métricas del grupo. Ejemplo: buscar por apellido `García` puede devolver varias fichas y sus conteos de riesgo.
- `get_customer_detail.py` (`GetCustomerDetail`): combina ficha y capturas de `CustomerRepository` con el historial de `AnalysisRepository`. Si no existe el cliente, lanza `CustomerNotFoundError`.

### Análisis: `customer_analysis/`

- `analyze_customers.py`: coordina análisis manuales y filas ya normalizadas de archivos. Primero valida las reglas de negocio de todas las filas, incluso las que tienen identidad incompleta; después comprueba con `Predictor.validate_features` la compatibilidad con el modelo de las filas activas. Solo cuando todo el lote es válido llama a `predict_many`, enviando exclusivamente las 14 variables de servicio. Cuando corresponde, guarda fichas, capturas, ejecuciones y predicciones dentro de una transacción.
- `analyze_customers_support.py`: contiene normalización de perfiles, validación de lotes y resolución de coincidencias.
- `analysis_persistence.py`: concentra el guardado transaccional del análisis.
- `preview_risk.py` (`PreviewRisk`): calcula una puntuación provisional sin guardar cambios.
- `recalculate_risk.py` (`RecalculateRisk`): predice usando la última captura de un cliente y agrega una ejecución y predicción al historial.

Ejemplo básico: al previsualizar un riesgo se consulta al cliente y se llama al Predictor, pero no se crea una fila en la base de datos.

### Gestión: `customer_management/`

- `update_customer.py` (`UpdateCustomer`): coordina cambios de identidad y servicio; si cambia el servicio, puede crear una captura y recalcular, conservando el historial.
- `customer_update_support.py`: valida y normaliza identidad, y busca duplicados.
- `customer_service_update.py`: compara y valida servicio, y prepara el resultado de riesgo cuando hay cambios.
- `change_customer_status.py` (`ChangeCustomerStatus`): cambia entre activo y dado de baja respetando la fecha y marcando el riesgo como desactualizado cuando corresponde.
- `delete_customer.py` (`DeleteCustomer`): solicita el borrado físico al repositorio dentro de `UnitOfWork` y confirma la transacción.

Ejemplo básico: si solo cambia el correo, `UpdateCustomer` guarda la ficha sin llamar al modelo. Si cambian variables del servicio, crea una captura nueva y, para un cliente activo, una predicción nueva.

## Imports

Importa desde la carpeta que corresponda. Ejemplos:

```python
from app.application.use_cases.customer_queries import SearchCustomers
from app.application.use_cases.customer_analysis import PreviewRisk
from app.application.use_cases.customer_management import DeleteCustomer
```

Los módulos de compatibilidad que antes estaban directamente en `use_cases/` se eliminaron. `use_cases/__init__.py` se conserva y reexporta los tres casos de consulta; para el resto, usa los subpaquetes funcionales.

## Límites y pruebas

Los casos dependen de DTO, Ports y Domain. No importan FastAPI, SQLite, Pandas, Scikit-learn ni Joblib. Las pruebas unitarias de Application usan dobles en memoria; las pruebas de integración pueden preparar SQLite temporal. En la última verificación completa del proyecto se aprobaron 212 pruebas.
