# Contexto del proyecto: Random Forest y abandono de clientes

Esta nota resume el trabajo realizado en `randomforest.ipynb` para poder retomarlo en otra sesión sin perder las decisiones tomadas.

## Objetivo del proyecto

Analizar el abandono de clientes (`churn`) y estudiar un modelo Random Forest. El notebook contiene el análisis exploratorio, la preparación de los datos, una línea base entrenada y evaluada, y comparaciones de hiperparámetros (`max_depth` y `min_samples_split`) mediante validación cruzada para estudiar el rendimiento y el sobreajuste.

El conjunto se carga desde:

```text
https://raw.githubusercontent.com/IBM/watson-studio-learning-path-assets/master/data/customer-churn-kaggle.csv
```

Tiene **3.333 filas y 21 columnas**. La variable objetivo es `churn`: `False` significa que el cliente permanece y `True` que abandona.

## Trabajo realizado en el notebook

El notebook contiene:

- Revisión de tipos, resumen estadístico, valores nulos, duplicados y distribución de `churn`.
- Comparaciones de las variables numéricas por clase y selección de las cuatro correlaciones numéricas más altas con `churn`.
- Comparaciones de permanencia y abandono según los planes, el estado y el código de área.
- Histogramas de las variables numéricas comparados por `churn`.
- Tabla con Q1, Q3, IQR y límites para identificar posibles valores atípicos.
- Mapa de calor de las correlaciones de las variables numéricas con `churn`.
- Una conclusión exploratoria sencilla, antes de entrenar el modelo.

Las secciones 31–37 preparan `X`, `y`, la división train/test y las transformaciones; no contienen entrenamiento de Random Forest.

## Resultados exploratorios que ya aparecen

- No se encontraron valores nulos ni filas duplicadas.
- **2.850 clientes (85,51 %) permanecen** y **483 (14,49 %) abandonan**; las clases están desbalanceadas.
- Promedios de quienes abandonan frente a quienes permanecen:
  - Llamadas al servicio al cliente: **2,23 frente a 1,45**.
  - Minutos de llamadas durante el día: **206,91 frente a 175,18**.
  - Mensajes de voz: **5,12 frente a 8,60**.
- Las mayores correlaciones numéricas individuales con `churn` rondan **0,21**: `customer service calls` (0,209), `total day minutes` (0,205), `total day charge` (0,205) y `total eve minutes` (0,093). Se interpretan como asociaciones, no como causas; minutos y cargos diurnos describen información parecida.
- La regla de 1,5 × IQR marca posibles valores atípicos en varias columnas. Los conteos más altos son `customer service calls` (**267**) y `total intl calls` (**78**). No se eliminan automáticamente.
- Abandono por plan internacional: **42,41 %** con el plan y **11,50 %** sin él.
- Abandono por plan de buzón de voz: **8,68 %** con el plan y **16,72 %** sin él.
- Los porcentajes de abandono entre códigos de área son parecidos (aproximadamente **14 %**). Las diferencias entre estados deben leerse con cautela porque varía la cantidad de clientes por estado.

## Decisiones acordadas para preparar los datos

- `y` será la variable objetivo `churn`.
- `X` contendrá el resto de las variables predictoras, excepto:
  - `churn`, porque es la variable objetivo.
  - `phone number`, porque es un identificador único.
  - `total day charge`, `total eve charge`, `total night charge` y `total intl charge`, porque representan información similar a las variables de minutos.
- Con esas exclusiones, `X` tiene **15 columnas**: 11 numéricas y 4 categóricas.
- Las variables categóricas son `state`, `area code`, `international plan` y `voice mail plan`. Aunque `area code` está guardada como número, se tratará como categoría.
- División train/test: **80/20**, `random_state=42` y `stratify=y` para conservar la proporción de clases.
- Las columnas numéricas pasan sin cambios (`passthrough`); no necesitan escalado para Random Forest.
- `OneHotEncoder(handle_unknown="ignore")` codifica las columnas categóricas.
- Un `Pipeline` reúne el `ColumnTransformer` y `RandomForestClassifier`. Al llamar a `fit(X_train, y_train)`, ajusta el preprocesador solo con entrenamiento y entrena el modelo; para `X_test` aplica las transformaciones aprendidas.
- Configuración inicial de Random Forest: 100 árboles y `random_state=42`, sin ponderación de clases. Evaluar exactitud, métricas por clase y matriz de confusión, prestando atención a la clase `churn=True`.
- Mantener el código sencillo, explicar cada paso y usar una caja de código separada por paso.

## Estructura actual de las últimas secciones

- **31.** Separación de variables predictoras y objetivo.
- **32.** División train/test estratificada.
- **33.** Dimensiones de los conjuntos.
- **34.** Cantidad y porcentaje de cada clase en los datos completos, entrenamiento y prueba.
- **35.** Listas de variables numéricas y categóricas.
- **36.** Preparador con `ColumnTransformer`: numéricas en `passthrough` y categóricas con `OneHotEncoder`.
- **37.** Creación del pipeline con preprocesador y Random Forest.
- **38.** Entrenamiento del pipeline.
- **39.** Revisión de las dimensiones transformadas.
- **40.** Predicciones sobre el conjunto de prueba.
- **41.** Evaluación inicial con exactitud y métricas por clase.
- **42.** Matriz de confusión.
- **43.** Obtención de probabilidades estimadas por clase.
- **44.** Tabla de realidad, predicción, probabilidades y acierto.
- **45.** Vista previa de diez casos.
- **46.** Diez casos con mayor probabilidad de abandono.
- **47.** Probabilidades medias agrupadas por resultado real.
- **48.** Evaluación de probabilidades con Brier score.
- **49.** Conteo de clientes reales y predichos.
- **50.** Cálculo de la curva ROC y ROC AUC.
- **51.** Gráfico de la curva ROC con `matplotlib`.
- **52.** Configuración de validación cruzada estratificada de cinco particiones.
- **53.** Definición de seis métricas.
- **54.** Evaluación del pipeline en las cinco particiones.
- **55.** Tabla de resultados por partición.
- **56.** Promedio y desviación estándar de las métricas.
- **57.** Inspección de la configuración actual del bosque.
- **58.** Comparación de las seis métricas entre entrenamiento y prueba.
- **59.** Brecha de entrenamiento y validación para cada métrica de la validación cruzada.
- **60.** Comparación de `max_depth` 5, 10, 15 y 20 mediante validación cruzada estratificada, mostrando promedios de entrenamiento/validación y sus brechas para seis métricas.
- **61.** Comparación de `min_samples_split` 5, 10, 15 y 20, manteniendo `max_depth=15`, con validación cruzada estratificada. La tabla agrupa por entrenamiento promedio, validación promedio, desviación estándar de validación y brecha media; incluye Accuracy, Precision, Recall, F1-score y ROC-AUC.

Dimensiones esperadas antes de transformar, con el conjunto actual:

| Conjunto | Dimensión |
|---|---:|
| `X` | `(3333, 15)` |
| `y` | `(3333,)` |
| `X_train` | `(2666, 15)` |
| `X_test` | `(667, 15)` |
| `y_train` | `(2666,)` |
| `y_test` | `(667,)` |

Con `random_state=42` y estratificación, los conteos esperados de las clases son:

| Conjunto | Permanece (`False`) | Abandona (`True`) |
|---|---:|---:|
| Completo | 2850 | 483 |
| Entrenamiento | 2280 | 386 |
| Prueba | 570 | 97 |

Al codificar, el número de columnas de `X` aumenta por las categorías de One-Hot Encoding. El notebook imprime las dimensiones finales.

## Estado y cómo continuar

- `randomforest.ipynb` conserva el análisis exploratorio y contiene las secciones 31–61 para preparar datos, entrenar y evaluar el pipeline Random Forest, comparar probabilidades, calcular ROC-AUC, ejecutar validación cruzada, revisar posible sobreajuste y comparar `max_depth` y `min_samples_split`.
- Las secciones 31–61 deben ejecutarse en orden en Jupyter para obtener las salidas visibles en el notebook. La validación cruzada, el análisis de brechas y las comparaciones de hiperparámetros se comprobaron con el conjunto real; `X_test` no se usó para seleccionar estos parámetros.
- Resultado de la línea base (100 árboles, sin ponderación de clases): matriz transformada `(2666, 69)`, exactitud **0,919**, y para `churn=True`: precisión **0,85**, recall **0,54**, F1 **0,66**. Matriz de confusión, filas reales y columnas predichas: `[[561, 9], [45, 52]]`.
- Las probabilidades se obtienen con `predict_proba` para los 667 casos de prueba. La tabla `comparacion` incluye realidad, predicción, probabilidades de permanencia y abandono en porcentaje, y si acertó. Se muestran los primeros diez casos y los diez de mayor probabilidad de abandono.
- En el conjunto de prueba, la probabilidad media de abandono fue **49,40 %** para quienes realmente abandonaron y **9,31 %** para quienes permanecieron. El Brier score fue **0,0644**.
- Conteos del conjunto de prueba: realidad **570 permanecen / 97 abandonan**; predicción **606 permanecen / 61 abandonan**.
- ROC AUC en prueba: **0,8967** (70 puntos/umbrales evaluados). La curva ROC se traza con la probabilidad de `churn=True`.
- La validación cruzada usa 5 particiones estratificadas sobre `X_train` y `y_train`; `X_test` se mantiene aparte. Métricas, promedio y desviación estándar (redondeados a 3 decimales):

  | Métrica | Promedio | Desviación estándar |
  |---|---:|---:|
  | Exactitud | 0,934 | 0,011 |
  | Precisión abandono | 0,927 | 0,049 |
  | Recall abandono | 0,593 | 0,080 |
  | F1 abandono | 0,720 | 0,060 |
  | ROC AUC | 0,908 | 0,004 |
  | Average Precision | 0,837 | 0,015 |
- Configuración del bosque: **100 árboles**, `max_depth=None`, `max_features="sqrt"` (8 de las 69 variables transformadas por división), `min_samples_split=2`, `min_samples_leaf=1`, `bootstrap=True`.
- Comparación directa entrenamiento/prueba: las seis métricas de entrenamiento son **1,000**. En prueba: exactitud **0,919**, precisión abandono **0,852**, recall abandono **0,536**, F1 **0,658**, ROC AUC **0,897** y Average Precision **0,777**. Las brechas train–prueba respectivas son **0,081**, **0,148**, **0,464**, **0,342**, **0,103** y **0,223**.
- En validación cruzada, el promedio de todas las métricas de entrenamiento también es **1,000**. Las brechas medias train–validación son: exactitud **0,066**, precisión abandono **0,073**, recall abandono **0,407**, F1 **0,280**, ROC AUC **0,092** y Average Precision **0,163**. La brecha alta de recall y F1, junto con métricas perfectas en entrenamiento, es una señal clara de sobreajuste.
- Primera prueba de hiperparámetros: se compararon profundidades máximas 5, 10, 15 y 20 con las mismas cinco particiones estratificadas sobre entrenamiento. Promedios de validación: `max_depth=5`, exactitud **0,859**, recall abandono **0,028**, F1 **0,055**; `max_depth=10`, **0,924**, **0,495**, **0,652**; `max_depth=15`, **0,939**, **0,604**, **0,739**; `max_depth=20`, **0,939**, **0,614**, **0,742**.
- La profundidad 5 reduce mucho la brecha, pero deja un recall de abandono muy bajo. La profundidad 20 supera ligeramente a 15 en recall y F1, pero tiene brechas entrenamiento-validación mayores: para recall **0,372** frente a **0,290**, y para F1 **0,251** frente a **0,205**. `max_depth=15` parece un primer equilibrio entre calidad de validación y menor sobreajuste; aún no se ha seleccionado definitivamente ni evaluado esta configuración en `X_test`.
- Segunda prueba de hiperparámetros: con `max_depth=15` fijo, se compararon `min_samples_split` 5, 10, 15 y 20 en las mismas cinco particiones estratificadas sobre entrenamiento. La desviación estándar informada es la de las puntuaciones de validación entre folds; la brecha media es el promedio de `train - validation` por fold. Precision, Recall y F1-score corresponden a `churn=True`.

  | `min_samples_split` | Métrica | Entrenamiento promedio | Validación promedio | Desv. estándar validación | Brecha media |
  |---:|---|---:|---:|---:|---:|
  | 5 | Accuracy | 0,976 | 0,935 | 0,011 | 0,041 |
  | 5 | Precision | 1,000 | 0,950 | 0,027 | 0,050 |
  | 5 | Recall | 0,834 | 0,583 | 0,073 | 0,251 |
  | 5 | F1-score | 0,910 | 0,720 | 0,058 | 0,189 |
  | 5 | ROC-AUC | 0,999 | 0,910 | 0,008 | 0,089 |
  | 10 | Accuracy | 0,970 | 0,932 | 0,007 | 0,037 |
  | 10 | Precision | 1,000 | 0,946 | 0,027 | 0,054 |
  | 10 | Recall | 0,790 | 0,567 | 0,058 | 0,222 |
  | 10 | F1-score | 0,882 | 0,707 | 0,043 | 0,175 |
  | 10 | ROC-AUC | 0,996 | 0,912 | 0,008 | 0,085 |
  | 15 | Accuracy | 0,965 | 0,931 | 0,012 | 0,035 |
  | 15 | Precision | 1,000 | 0,944 | 0,033 | 0,056 |
  | 15 | Recall | 0,762 | 0,557 | 0,087 | 0,205 |
  | 15 | F1-score | 0,865 | 0,697 | 0,072 | 0,168 |
  | 15 | ROC-AUC | 0,993 | 0,909 | 0,006 | 0,084 |
  | 20 | Accuracy | 0,960 | 0,934 | 0,014 | 0,026 |
  | 20 | Precision | 0,997 | 0,962 | 0,031 | 0,036 |
  | 20 | Recall | 0,723 | 0,567 | 0,098 | 0,156 |
  | 20 | F1-score | 0,839 | 0,709 | 0,079 | 0,129 |
  | 20 | ROC-AUC | 0,991 | 0,913 | 0,006 | 0,077 |
- En esta comparación, `min_samples_split=20` tiene las brechas medias más bajas para las cinco métricas y el mejor ROC-AUC promedio de validación (**0,913**), mientras que `min_samples_split=5` ofrece el mayor Recall (**0,583**) y F1-score (**0,720**) de validación. Hay un compromiso entre controlar la brecha y detectar más abandonos; no se selecciona definitivamente un valor ni se evalúa aún esta configuración en `X_test`.
- El código de las secciones 60 y 61 usa `clone` para no modificar la configuración original de `pipeline_rf`. No se han ajustado todavía umbrales.

## Punto de reanudación del estudio

El trabajo queda documentado hasta la **sección 61** de `randomforest.ipynb`. La prioridad acordada para continuar es **reducir el sobreajuste**, vigilando que Recall y F1-score para `churn=True` no se deterioren demasiado.

- `max_depth=15` sigue siendo una elección provisional basada en la primera comparación; `min_samples_split=20` es el candidato provisional de la segunda porque presentó las brechas más bajas. Ninguno se considera una selección final.
- Las comparaciones se hicieron variando un hiperparámetro a la vez. Antes de fijar la configuración, conviene comprobar en validación cruzada el comportamiento conjunto de los candidatos y revisar el compromiso entre brecha y detección de abandonos.
- Mantener `X_test` reservado durante cualquier selección. Cuando se acuerde la configuración final usando solo validación cruzada, evaluar el conjunto de prueba una sola vez y registrar sus métricas.
- No se han ajustado `min_samples_leaf`, `class_weight` ni el umbral de clasificación. La elección del siguiente experimento queda pendiente; la guía de preguntas y prompts está en `PREGUNTAS_Y_PROMPTS_RANDOMFOREST.md`.
