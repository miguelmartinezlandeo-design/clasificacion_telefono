# Guía de la capa Domain

## ¿Qué es Domain?

`app/domain/` contiene conceptos y reglas propias del negocio de ClienteAlerta. Aquí se define qué es un cliente, cómo se representa una captura del servicio y qué significa una predicción. Esta capa no debe depender de FastAPI, SQLite, Pandas ni del modelo Random Forest. Así, sus reglas se pueden revisar y probar sin iniciar la web ni acceder a la base de datos.

Las clases usan principalmente tipos estándar de Python y `dataclass`. Las entidades son inmutables (`frozen=True`): después de crearlas, sus valores no se cambian silenciosamente. Si una regla no se cumple durante la creación, se produce `DomainError`.

## Archivos de la carpeta

### `app/domain/__init__.py`

Marca `domain` como paquete Python y lo describe como el lugar de los conceptos puros del negocio. No define entidades ni reglas por sí mismo.

### `app/domain/exceptions.py`

Define `DomainError`, la excepción común para señalar que un dato o una combinación de datos infringe una regla del negocio. Hereda de `ValueError`, por lo que también se comporta como un error de valor inválido. Domain no usa excepciones HTTP: la capa web podrá traducir este error cuando se conecte con estas reglas.

## Entidades

Las entidades reúnen datos relacionados y validan que su estado sea coherente.

### `app/domain/entities/__init__.py`

Marca el subpaquete de entidades. No contiene lógica adicional.

### `app/domain/entities/customer.py` — `Customer`

Representa la ficha de una persona cliente: identificador interno, nombre, apellidos, teléfono, correo, estado, fecha de baja opcional, número externo opcional e indicador `risk_stale`.

Al construirla comprueba que el identificador sea positivo, que el estado pertenezca a `CustomerStatus` y que la fecha de baja concuerde con el estado: un cliente activo no debe tener fecha de baja y uno dado de baja sí debe tenerla. También valida los tipos del indicador y del número externo.

Se utiliza una entidad porque estos datos describen una misma ficha, identificada por `customer_id`. No se valida aquí el formato del teléfono, del correo ni la presencia del nombre; esas reglas no están implementadas en este archivo.

### `app/domain/entities/service_snapshot.py` — `ServiceSnapshot`

Representa una captura histórica de los datos de servicio de un cliente, identificada por el cliente, la fecha de captura y, cuando existe, el identificador de captura.

Incluye las 14 variables del modelo: antigüedad de cuenta, mensajes de buzón, minutos y llamadas de día/tarde/noche/internacionales, llamadas al servicio al cliente, estado geográfico y los indicadores de plan internacional y buzón. `MODEL_FEATURES` conserva además los nombres y el orden del contrato original del pipeline.

Las constantes `INTEGER_FIELDS` y `MINUTE_FIELDS` permiten aplicar las validaciones en grupos sencillos. La clase comprueba identificadores y fecha, que los conteos sean enteros no negativos, que los minutos sean números finitos no negativos, que el estado geográfico sea texto no vacío y que los planes sean `yes` o `no`. Domain no limita el estado a las categorías que aprendió un modelo: esas categorías pueden cambiar al sustituir el artefacto y se consultan desde el adaptador Predictor. No incluye información personal para evitar mezclar la identidad del cliente con los datos predictivos.

### `app/domain/entities/analysis_run.py` — `AnalysisRun`

Representa una ejecución del análisis: fecha, origen de los datos, nombre del artefacto del modelo y versión de Scikit-learn. También puede guardar el identificador asignado al persistirla, los umbrales y el horizonte.

Valida que los metadatos sean utilizables y que el horizonte sea `general`. Los umbrales permitidos son 0.30 y 0.70, obtenidos de las constantes de `RiskLevel`; no define un segundo clasificador. `field(default_factory=...)` crea objetos `RiskProbability` para los umbrales predeterminados.

Se conserva la versión del modelo y el artefacto para que cada predicción histórica pueda asociarse con la ejecución que la generó.

### `app/domain/entities/prediction.py` — `Prediction`

Representa el resultado asociado a un cliente, una captura y una ejecución del análisis. Contiene probabilidad, nivel y, opcionalmente, identificador de predicción.

Comprueba que los identificadores sean positivos y que los valores de probabilidad y nivel sean objetos de valor del tipo correcto. Para verificar la coherencia entre probabilidad y categoría, delega en `RiskLevel.from_probability`. Esto evita repetir los umbrales en la entidad.

## Objetos de valor

Los objetos de valor representan conceptos pequeños con valores válidos y comportamiento propio; no identifican una ficha histórica como lo hace una entidad.

### `app/domain/value_objects/__init__.py`

Marca el subpaquete de objetos de valor. No reexporta clases ni implementa reglas.

### `app/domain/value_objects/customer_status.py` — `CustomerStatus`

Define los estados admitidos: `ACTIVE` (`active`) y `CHURNED` (`churned`). Al intentar construir un estado desconocido, `_missing_` convierte el valor inválido en `DomainError`. `Customer` usa este objeto para comprobar la coherencia con la fecha de baja.

### `app/domain/value_objects/risk_probability.py` — `RiskProbability`

Representa una probabilidad válida entre 0 y 1, incluidos ambos extremos. Rechaza booleanos, valores que no sean números reales, infinitos, `NaN` y valores fuera de rango. Convierte el valor aceptado a `float` y es inmutable.

Este objeto evita que las entidades reciban una probabilidad fuera del intervalo esperado. Los porcentajes de la interfaz deben convertirse a la escala 0–1 antes de crear este objeto.

### `app/domain/value_objects/risk_level.py` — `RiskLevel`

Define las tres categorías: `LOW`, `MEDIUM` y `HIGH`. También centraliza los umbrales definitivos y el único método que clasifica una probabilidad:

- Bajo: menor que 0.30.
- Medio: desde 0.30 hasta 0.70, ambos incluidos.
- Alto: mayor que 0.70.

`from_probability` exige un `RiskProbability` y devuelve el nivel correspondiente. `Prediction` llama a este método para verificar su categoría, mientras que `AnalysisRun` reutiliza las constantes para validar los umbrales guardados.

## Cómo se relacionan

```text
Customer ─────────────── identifica al cliente
   │
   └── ServiceSnapshot ─ guarda sus 14 variables en una fecha
            │
            └── Prediction ─ relaciona cliente + captura + ejecución
                    │
                    ├── RiskProbability ─ valor entre 0 y 1
                    ├── RiskLevel ─ categoría calculada desde la probabilidad
                    └── AnalysisRun ─ origen y metadatos del análisis
```

La relación se expresa con identificadores. Domain no consulta la base de datos ni carga el modelo: representa los datos y comprueba reglas cuando las entidades y los objetos de valor se construyen.

## Por qué se eligió este diseño

- **Clases pequeñas y explícitas:** los campos de cada concepto se pueden leer y explicar directamente.
- **`dataclass(frozen=True)`:** reduce código repetitivo y protege las instancias frente a cambios accidentales.
- **`Enum` para categorías cerradas:** evita representar estados o niveles con textos arbitrarios.
- **`DomainError` para reglas del negocio:** expresa errores sin acoplar Domain a la API web.
- **Validación al construir los objetos:** evita que una entidad válida se cree con identificadores, estados, fechas o probabilidades incoherentes.
- **Clasificación en un solo lugar:** `RiskLevel.from_probability` es el punto único de decisión para las categorías de riesgo.
- **Sin dependencias de infraestructura:** Domain se puede probar aisladamente, sin SQLite, FastAPI ni cargar el artefacto del modelo.

## Límite de esta capa

Domain describe y valida los conceptos centrales, pero no busca clientes, ejecuta predicciones, guarda registros ni expone endpoints. Esas tareas pertenecen a Application y a los adaptadores de infraestructura. Las pruebas unitarias del dominio están en `tests/unit/domain/test_values_and_entities.py`.
