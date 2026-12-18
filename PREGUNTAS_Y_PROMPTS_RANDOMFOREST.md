# Preguntas y prompts reconstruidos: Random Forest

Este documento conserva la ruta de preguntas que ayuda a entender las decisiones del estudio y a continuarlo de forma coherente. Complementa [`CONTEXTO_RANDOMFOREST.md`](CONTEXTO_RANDOMFOREST.md) y el notebook [`randomforest.ipynb`](randomforest.ipynb).

## Nota sobre la reconstrucción

Los prompts de abajo están **reconstruidos a partir de las decisiones, el código y los resultados disponibles**. No son una transcripción literal de todos los mensajes históricos. Se registran así para no inventar citas y, a la vez, dejar una guía reproducible para futuras sesiones.

## Ruta seguida hasta el estado actual

### 1. Definir el objetivo y entender los datos

**Pregunta guía:** ¿Qué queremos predecir y qué significa cada clase?

**Prompt reconstruido:**

> Revisa el conjunto de datos de abandono de clientes. Identifica la variable objetivo, el significado de sus clases, el tamaño del conjunto, los tipos de variables y los problemas de calidad que debamos considerar antes de modelar.

**Decisión y resultado:** La variable objetivo es `churn`; `False` significa que el cliente permanece y `True` que abandona. El conjunto tiene 3.333 filas y 21 columnas, con 483 casos de abandono (14,49 %). No se encontraron nulos ni duplicados y las clases están desbalanceadas.

### 2. Explorar señales y posibles problemas

**Pregunta guía:** ¿Qué patrones descriptivos aparecen y cómo deben interpretarse?

**Prompt reconstruido:**

> Compara las variables y tasas de abandono entre las clases. Resume asociaciones relevantes, planes de servicio y posibles valores atípicos. Distingue asociación de causalidad y no elimines observaciones automáticamente solo por la regla IQR.

**Decisión y resultado:** Se observaron diferencias en llamadas al servicio al cliente, minutos diurnos y planes contratados. Se revisaron correlaciones y posibles atípicos; no se interpretan como causas ni se eliminan automáticamente.

### 3. Preparar predictores y evitar fuga de información

**Pregunta guía:** ¿Qué columnas se deben excluir y cómo se debe ajustar el preprocesamiento?

**Prompt reconstruido:**

> Define `X` e `y` para predecir `churn`. Excluye identificadores y columnas redundantes justificadamente; separa entrenamiento y prueba de forma estratificada; codifica las categorías dentro de un pipeline para que el preprocesamiento se ajuste solo con cada conjunto de entrenamiento.

**Decisión y resultado:** `y=churn`; se excluyeron `phone number` y las cuatro columnas de cargos por su redundancia con minutos. `area code` se trata como categórica. La partición es 80/20 con `random_state=42` y estratificación; el pipeline combina `ColumnTransformer`, `OneHotEncoder` y Random Forest.

### 4. Establecer una línea base

**Pregunta guía:** ¿Cómo funciona el modelo inicial y qué errores comete en la clase minoritaria?

**Prompt reconstruido:**

> Entrena una línea base de Random Forest y evalúala con matriz de confusión, precisión, Recall y F1 para `churn=True`, además de Accuracy. Añade probabilidades, ROC-AUC y una medida de calibración; interpreta el resultado considerando el desbalance de clases.

**Decisión y resultado:** La línea base usa 100 árboles y `random_state=42`. En prueba obtuvo Accuracy 0,919; para `churn=True`, Precision 0,852, Recall 0,536 y F1 0,658; ROC-AUC 0,8967 y Brier score 0,0644. El Recall relativamente bajo hizo importante evaluar más que la exactitud.

### 5. Medir variabilidad y posible sobreajuste con validación cruzada

**Pregunta guía:** ¿El rendimiento se mantiene entre particiones y cuánto separa al entrenamiento de la validación?

**Prompt reconstruido:**

> Usa validación cruzada estratificada de cinco particiones solo sobre `X_train` y `y_train`. Calcula las métricas en entrenamiento y validación por fold, resume promedios, desviaciones estándar y brechas train–validación. Mantén `X_test` apartado.

**Decisión y resultado:** Se fijó `StratifiedKFold(n_splits=5, shuffle=True, random_state=42)`. La línea base tuvo puntuaciones de entrenamiento perfectas y brechas altas especialmente en Recall y F1, señal de sobreajuste. Las métricas de Precision, Recall y F1 se enfocan en `churn=True`.

### 6. Comparar `max_depth`

**Pregunta guía:** ¿Qué profundidades reducen el sobreajuste sin limitar demasiado la detección de abandonos?

**Prompt reconstruido:**

> Compara `max_depth` 5, 10, 15 y 20 con los mismos folds estratificados. Presenta rendimiento de entrenamiento y validación y sus brechas. Interpreta Recall y F1 de `churn=True` junto con las demás métricas; no uses el conjunto de prueba para elegir.

**Decisión y resultado:** `max_depth=5` mostró Recall de validación muy bajo (0,028). Las profundidades 15 y 20 dieron F1 0,739 y 0,742; 20 mejoró levemente el Recall, pero con brechas mayores. `max_depth=15` quedó como opción provisional, no definitiva.

### 7. Comparar `min_samples_split`

**Pregunta guía:** ¿Aumentar el mínimo de muestras para dividir reduce la brecha manteniendo un rendimiento útil?

**Prompt reconstruido:**

> Manteniendo `max_depth=15`, compara `min_samples_split` 5, 10, 15 y 20 con las mismas cinco particiones. Agrupa las columnas por promedio de entrenamiento, promedio de validación, desviación estándar de validación y brecha media; dentro de cada grupo muestra Accuracy, Precision, Recall, F1-score y ROC-AUC. Conserva `X_test` como evaluación final.

**Decisión y resultado:** `min_samples_split=20` tuvo las brechas más bajas para las cinco métricas y ROC-AUC promedio de validación 0,913. `min_samples_split=5` tuvo el mayor Recall (0,583) y F1-score (0,720). Se identificó un compromiso entre reducir brechas y detectar más abandonos; todavía no se ha elegido un valor definitivo.

### 8. Registrar el punto de reanudación

**Pregunta guía:** ¿Qué debemos conservar para no perder las decisiones y cómo debe continuarse el estudio?

**Prompt reconstruido:**

> Resume hasta qué sección llegó el notebook, las decisiones y resultados comprobados, qué sigue siendo provisional y qué conjunto debe permanecer reservado. Crea además una guía de las preguntas que condujeron al estado actual, identificando claramente cualquier reconstrucción retrospectiva.

**Decisión y resultado:** El notebook llega a la sección 62. La prioridad acordada es **reducir el sobreajuste**, vigilando Recall y F1 para `churn=True`. `max_depth=15` y `min_samples_split=20` siguen siendo candidatos provisionales; `X_test` no se debe usar para seleccionar parámetros.

### 9. Comparar `min_samples_leaf`

**Pregunta guía:** ¿Exigir más observaciones en cada hoja reduce el sobreajuste sin perder demasiada capacidad para detectar abandonos?

**Prompt reconstruido:**

> Manteniendo `n_estimators=100`, `max_depth=15` y `min_samples_split=20`, compara `min_samples_leaf` 1, 5, 10 y 20 en las mismas cinco particiones estratificadas de `X_train` y `y_train`. Presenta los promedios de entrenamiento y validación, la desviación estándar de validación y las brechas para Accuracy, Precision, Recall, F1-score y ROC-AUC. Interpreta especialmente Recall y F1 para `churn=True`, y conserva `X_test` para la evaluación final.

**Decisión y resultado:** `min_samples_leaf=20` redujo las brechas, pero el Recall de validación cayó a 0,036. `min_samples_leaf=1` obtuvo el mayor Accuracy (0,934), Recall (0,567), F1 (0,709) y ROC-AUC (0,913) de validación entre los candidatos. Por ahora es el candidato más prometedor para conservar la detección de abandonos, sin ser una selección final.

### 10. Comparar el número de árboles

**Pregunta guía:** ¿Aumentar el número de árboles mejora la exactitud y mantiene la detección de clientes que abandonan?

**Prompt reconstruido:**

> Compara `n_estimators` 50, 100, 150, 200 y 250. Mantén `max_depth=15`, `min_samples_split=20` y `min_samples_leaf=1` fijos, y usa las mismas cinco particiones estratificadas de `X_train` y `y_train`. Muestra los promedios de Exactitud, Recall y F1 para `churn=True` con código sencillo dividido en bloques. No uses `X_test` para elegir el número de árboles.

**Decisión y resultado:** Con los demás parámetros fijados y cinco particiones de entrenamiento, 100 árboles obtuvo la mayor Exactitud (0,934), Recall (0,567) y F1 (0,709) medios. Probar más árboles no mejoró estos resultados; 100 queda como candidato provisional. `X_test` no se utilizó.

### 11. Comparar `max_features`

**Pregunta guía:** ¿Cuántas variables conviene considerar en cada división del árbol para mejorar la clasificación sin perder la detección de `churn=True`?

**Prompt reconstruido:**

> Compara `max_features` con `sqrt`, `log2`, `0.5` y `None`. Mantén fijos `n_estimators=100`, `max_depth=15`, `min_samples_split=20` y `min_samples_leaf=1`. Usa las mismas cinco particiones estratificadas de `X_train` y `y_train`, y presenta el promedio y la desviación estándar de Exactitud, Precision, Recall y F1 para `churn=True`. Explica que `max_features` determina cuántas variables se consideran en cada división y no uses `X_test` para seleccionar.

**Decisión y resultado:** `0.5` y `None` obtuvieron Exactitud media de 0,950 y Recall/F1 muy similares. `0.5` tuvo un F1 ligeramente mayor; `None`, un Recall ligeramente mayor. Se conservan como candidatos, sin afirmar significancia estadística formal y sin usar `X_test`.

### 12. Entrenar y evaluar el pipeline con los parámetros elegidos

**Pregunta guía:** ¿Cómo se comporta el Random Forest final en los datos de entrenamiento y en los datos de prueba?

**Prompt reconstruido:**

> Crea un pipeline Random Forest con `n_estimators=100`, `max_depth=15`, `min_samples_split=20`, `min_samples_leaf=1` y `max_features=0.5`. Ajusta con `X_train` y `y_train`, genera predicciones para entrenamiento y prueba, muestra una vista de diez valores reales y predichos en prueba y calcula `accuracy_score` para ambos conjuntos. Mantén el código sencillo y termina el análisis en esas dos puntuaciones.

**Decisión y resultado:** El pipeline obtuvo Accuracy **0,973** en entrenamiento y **0,940** en prueba. La evaluación reportada se limita a esas dos puntuaciones.

## Resultados anteriores de `min_samples_split`

El criterio de prioridad ya respondido es reducir el sobreajuste. Para seguir comparando, conviene observar las brechas junto con el rendimiento de validación y no aceptar una reducción de sobreajuste que haga caer demasiado el Recall.

| `min_samples_split` | Recall de validación | F1-score de validación | Brecha de Recall | Brecha de F1 |
|---:|---:|---:|---:|---:|
| 5 | 0,583 | 0,720 | 0,251 | 0,189 |
| 10 | 0,567 | 0,707 | 0,222 | 0,175 |
| 15 | 0,557 | 0,697 | 0,205 | 0,168 |
| 20 | 0,567 | 0,709 | 0,156 | 0,129 |

`min_samples_split=20` era el candidato provisional más alineado con la prioridad de brechas menores. La comparación posterior de `min_samples_leaf` mostró que reducir las brechas puede venir acompañado de una pérdida severa de Recall. Falta comprobar el comportamiento conjunto de los candidatos antes de elegir configuración.

## Preguntas abiertas para la siguiente sesión

1. ¿Qué pequeña combinación de `max_depth`, `min_samples_split` y `min_samples_leaf` conviene comparar usando solo validación cruzada?
2. ¿Probar `class_weight` o estudiar el umbral podría mejorar la detección de `churn=True` sin usar `X_test` para seleccionar?
3. ¿Qué nivel de Recall de validación se considera aceptable al priorizar brechas más bajas?
4. Una vez elegida la configuración con validación cruzada, ¿se puede congelar esa decisión y evaluar `X_test` una sola vez?

La pregunta 4 es una regla metodológica para el cierre: el conjunto de prueba debe estimar el rendimiento final, no servir para volver a escoger hiperparámetros.

## Prompt para retomar el trabajo

> Retomemos el estudio de Random Forest después de la sección 65 de `randomforest.ipynb`. Lee `CONTEXTO_RANDOMFOREST.md` y este archivo. El pipeline con `n_estimators=100`, `max_depth=15`, `min_samples_split=20`, `min_samples_leaf=1` y `max_features=0.5` obtuvo Accuracy 0,973 en entrenamiento y 0,940 en prueba. `X_test` ya se usó para esta evaluación; no lo uses para reajustar los parámetros.
