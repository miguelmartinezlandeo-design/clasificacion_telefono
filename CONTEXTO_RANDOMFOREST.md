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
- **62.** Comparación de `min_samples_leaf` 1, 5, 10 y 20, manteniendo `n_estimators=100`, `max_depth=15` y `min_samples_split=20`. Se usan las mismas cinco particiones estratificadas sobre entrenamiento y se deja `X_test` reservado.
- **63.** Comparación de `n_estimators` 50, 100, 150, 200 y 250, manteniendo `max_depth=15`, `min_samples_split=20` y `min_samples_leaf=1`. Se comparan los promedios de validación para Exactitud, Recall y F1 de `churn=True` en las mismas cinco particiones; `X_test` se mantiene reservado.
- **64.** Comparación de `max_features` (`sqrt`, `log2`, `0.5` y `None`), manteniendo 100 árboles, `max_depth=15`, `min_samples_split=20` y `min_samples_leaf=1`. Se muestran promedio y desviación estándar de Exactitud, Precision, Recall y F1 en cinco particiones estratificadas; `X_test` sigue reservado.
- **65.** Creación del pipeline Random Forest con los parámetros elegidos; ajuste con `X_train`, predicciones para entrenamiento y prueba, y comparación de `accuracy_score` en ambos conjuntos.
- **66.** Matriz de confusión del pipeline optimizado en `X_test`, con filas para valores reales y columnas para predicciones; clases en orden `False` (permanece) y `True` (abandona).
- **67.** Reporte de clasificación del pipeline optimizado en `X_test`, con Precision, Recall, F1-score y soporte para ambas clases. La interpretación pone especial atención en el Recall de `churn=True`.
- **68.** Obtención de las probabilidades de permanencia y abandono para `X_test` desde el pipeline optimizado.
- **69.** Tabla de probabilidades de ambas clases para una muestra de diez clientes.
- **70.** Promedio de las probabilidades de permanencia y abandono agrupado por resultado real.
- **71.** Evaluación de las probabilidades de abandono mediante Brier score.
- **72.** Cálculo de ROC AUC con la probabilidad de `churn=True`.
- **73.** Gráfico de la curva ROC para distintos umbrales.
- **74.** Cálculo de Average Precision para `churn=True`.
- **75.** Conclusión sobre las probabilidades y las métricas de ranking del modelo optimizado.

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

- `randomforest.ipynb` conserva el análisis exploratorio y contiene las secciones 31–75 para preparar datos, entrenar y evaluar el pipeline Random Forest, comparar probabilidades, calcular ROC-AUC y Average Precision, ejecutar validación cruzada, revisar posible sobreajuste y comparar hiperparámetros.
- Las secciones 31–75 deben ejecutarse en orden en Jupyter para obtener las salidas visibles en el notebook. La selección de parámetros se hizo con validación cruzada sobre entrenamiento; las secciones 65–75 evalúan el modelo elegido en `X_test`.
- `X_test` ya se utilizó para la evaluación final de las secciones 65–75. No debe reutilizarse para ajustar hiperparámetros; los experimentos posteriores deben basarse en validación cruzada sobre entrenamiento.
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

### Tercera prueba: `min_samples_leaf`

Con `n_estimators=100`, `max_depth=15` y `min_samples_split=20` fijos, se compararon `min_samples_leaf` 1, 5, 10 y 20 mediante las mismas cinco particiones estratificadas de `X_train` y `y_train`. La desviación estándar corresponde a las puntuaciones de validación entre folds; la brecha media es entrenamiento menos validación. Precision, Recall y F1-score corresponden a `churn=True`.

| `min_samples_leaf` | Métrica | Entrenamiento promedio | Validación promedio | Desv. estándar validación | Brecha media |
|---:|---|---:|---:|---:|---:|
| 1 | Accuracy | 0,960 | 0,934 | 0,014 | 0,026 |
| 1 | Precision | 0,997 | 0,962 | 0,031 | 0,036 |
| 1 | Recall | 0,723 | 0,567 | 0,098 | 0,156 |
| 1 | F1-score | 0,839 | 0,709 | 0,079 | 0,129 |
| 1 | ROC-AUC | 0,991 | 0,913 | 0,006 | 0,077 |
| 5 | Accuracy | 0,936 | 0,907 | 0,006 | 0,029 |
| 5 | Precision | 0,991 | 0,933 | 0,061 | 0,059 |
| 5 | Recall | 0,561 | 0,386 | 0,050 | 0,175 |
| 5 | F1-score | 0,716 | 0,543 | 0,046 | 0,173 |
| 5 | ROC-AUC | 0,977 | 0,904 | 0,011 | 0,073 |
| 10 | Accuracy | 0,905 | 0,884 | 0,007 | 0,020 |
| 10 | Precision | 0,987 | 0,967 | 0,050 | 0,020 |
| 10 | Recall | 0,346 | 0,212 | 0,066 | 0,134 |
| 10 | F1-score | 0,511 | 0,343 | 0,083 | 0,168 |
| 10 | ROC-AUC | 0,967 | 0,904 | 0,017 | 0,062 |
| 20 | Accuracy | 0,864 | 0,860 | 0,002 | 0,004 |
| 20 | Precision | 0,993 | 0,960 | 0,089 | 0,033 |
| 20 | Recall | 0,060 | 0,036 | 0,014 | 0,023 |
| 20 | F1-score | 0,112 | 0,070 | 0,026 | 0,042 |
| 20 | ROC-AUC | 0,943 | 0,895 | 0,010 | 0,048 |

- `min_samples_leaf=20` presenta las brechas menores en Recall y F1, pero su Recall promedio de validación cae a **0,036**, por lo que detecta muy pocos abandonos.
- `min_samples_leaf=1` obtiene los mejores promedios de validación en Accuracy (**0,934**), Recall (**0,567**), F1 (**0,709**) y ROC-AUC (**0,913**) entre los cuatro candidatos. Es el candidato más prometedor si se prioriza mantener la detección de abandono; todavía no es una elección final.
- El experimento no usa `X_test`. La celda con el código de la sección 62 genera la tabla completa al ejecutarse en Jupyter.

### Cuarta prueba: `n_estimators`

En la sección 63 se compararon 50, 100, 150, 200 y 250 árboles con `max_depth=15`, `min_samples_split=20` y `min_samples_leaf=1` fijos. Se utilizaron las mismas cinco particiones estratificadas sobre `X_train` y `y_train`; `X_test` permaneció reservado.

| `n_estimators` | Exactitud validación | Recall abandono | F1 abandono |
|---:|---:|---:|---:|
| 50 | 0,931 | 0,560 | 0,697 |
| 100 | 0,934 | 0,567 | 0,709 |
| 150 | 0,933 | 0,560 | 0,702 |
| 200 | 0,930 | 0,544 | 0,688 |
| 250 | 0,929 | 0,539 | 0,684 |

100 árboles obtuvo los mejores promedios de las tres métricas. Añadir más árboles no mejoró la validación en esta comparación; 50 quedó cerca, pero ligeramente por debajo. Por ahora, 100 es el candidato más conveniente, sin que esto constituya una selección final del resto de hiperparámetros.

### Quinta prueba: `max_features`

Con 100 árboles, `max_depth=15`, `min_samples_split=20` y `min_samples_leaf=1` fijos, se compararon `sqrt`, `log2`, `0.5` y `None` usando las mismas cinco particiones estratificadas de `X_train` y `y_train`. La tabla muestra promedio ± desviación estándar entre particiones:

`max_features` controla cuántas de las aproximadamente 69 variables transformadas se consideran en cada división: `sqrt` considera unas 8, `log2` unas 6, `0.5` alrededor de 34 y `None` todas. No limita el número total de variables usadas por el bosque.

| `max_features` | Exactitud | Precision abandono | Recall abandono | F1 abandono |
|---|---:|---:|---:|---:|
| `sqrt` | 0,934 ± 0,014 | 0,962 ± 0,031 | 0,567 ± 0,098 | 0,709 ± 0,079 |
| `log2` | 0,915 ± 0,007 | 0,982 ± 0,017 | 0,420 ± 0,048 | 0,587 ± 0,048 |
| `0.5` | 0,950 ± 0,012 | 0,897 ± 0,050 | 0,743 ± 0,048 | 0,813 ± 0,045 |
| `None` | 0,950 ± 0,010 | 0,889 ± 0,039 | 0,746 ± 0,047 | 0,811 ± 0,041 |

`0.5` y `None` obtuvieron la misma Exactitud media (0,950) y resultados de Recall y F1 muy parecidos. `0.5` tuvo un F1 ligeramente mayor (0,813 frente a 0,811); `None` tuvo un Recall apenas mayor (0,746 frente a 0,743). `log2` obtuvo la mayor Precision (0,982), pero menor Recall (0,420) y F1 (0,587). Las diferencias entre `0.5` y `None` son pequeñas y no constituyen una prueba formal de significancia. Ambos valores quedan como candidatos; `0.5` considera aproximadamente la mitad de las variables disponibles en cada división.

### Sexta prueba: pipeline con los parámetros elegidos

Se creó un pipeline con `n_estimators=100`, `max_depth=15`, `min_samples_split=20`, `min_samples_leaf=1` y `max_features=0.5`. Se ajustó con `X_train` y `y_train`, se obtuvieron predicciones para entrenamiento y prueba, y se muestra una vista de los primeros diez valores reales y predichos en prueba.

| Conjunto | Accuracy |
|---|---:|
| Entrenamiento | 0,973 |
| Prueba | 0,940 |

La diferencia entre Accuracy de entrenamiento y prueba es 0,033 (3,3 puntos porcentuales). El modelo acertó el 94,0 % de los casos de prueba en esta evaluación. Las secciones 66 y 67 completan la evaluación mostrando los errores por clase y las métricas del reporte de clasificación.

### Matriz de confusión y reporte del modelo optimizado

Las secciones 66 y 67 calculan ambas métricas sobre `y_test` y `predicciones_test_optimizado`, generadas por el pipeline de la sección 65. La matriz presenta primero `False` (permanece) y después `True` (abandona), con las clases reales en filas y las predichas en columnas. El reporte incluye las métricas para ambas clases; la interpretación prioriza el Recall de `churn=True`, es decir, la proporción de abandonos reales que detecta el modelo.

Resultados en el conjunto de prueba:

| Real (filas) / predicho (columnas) | Permanece (`False`) | Abandona (`True`) |
|---|---:|---:|
| Permanece (`False`) | 560 | 10 |
| Abandona (`True`) | 30 | 67 |

El modelo detectó **67 de los 97 abandonos** y no detectó **30**; además, clasificó erróneamente como abandono a 10 clientes que permanecían.

| Clase | Precision | Recall | F1-score | Casos |
|---|---:|---:|---:|---:|
| Permanece (`False`) | 0,949 | 0,982 | 0,966 | 570 |
| Abandona (`True`) | 0,870 | 0,691 | 0,770 | 97 |

La exactitud del reporte es **0,940**. Frente a la línea base, el Recall de abandono subió de **0,536** a **0,691**, y el F1 de **0,658** a **0,770**. Aun así, el modelo no detecta cerca del 31 % de los clientes que abandonan, por lo que esa clase sigue siendo el principal aspecto a vigilar. Estos resultados completan la descripción del conjunto de prueba; no se deben usar para volver a seleccionar o ajustar hiperparámetros.

### Probabilidades, Brier score, ROC AUC y Average Precision

Las secciones 68–74 usan `predict_proba` del pipeline optimizado para obtener las probabilidades de ambas clases. La tabla por resultado real muestra el promedio de dichas probabilidades:

| Resultado real | Prob. permanece | Prob. abandono |
|---|---:|---:|
| Abandona | 37,55 % | 62,45 % |
| Permanece | 93,14 % | 6,86 % |

| Métrica en prueba | Resultado | Interpretación breve |
|---|---:|---|
| Brier score | 0,0545 | Menor es mejor; mide el error de las probabilidades de abandono. |
| ROC AUC | 0,8697 | Mide la capacidad de ordenar abandonos por encima de quienes permanecen a través de distintos umbrales. |
| Average Precision | 0,7953 | Resume precisión y recall de `churn=True` a través de distintos umbrales; es útil con la clase minoritaria. |

En comparación con la línea base evaluada en prueba, el Brier score mejoró de **0,0644** a **0,0545** y Average Precision aumentó de **0,777** a **0,7953**; ROC AUC bajó de **0,8967** a **0,8697**. El resultado es mixto: mejora el error probabilístico y Average Precision, pero la capacidad de ordenación medida por ROC AUC es menor. Las probabilidades medias muestran que el modelo asigna más probabilidad de abandono a quienes realmente abandonan que a quienes permanecen. Estas métricas describen el modelo elegido y no se deben usar para volver a ajustar parámetros, porque `X_test` es el conjunto de evaluación final.

## Punto de reanudación del estudio

El trabajo queda documentado hasta la **sección 75** de `randomforest.ipynb`. La evaluación incluye clasificación, probabilidades por clase, Brier score, ROC AUC y Average Precision, con especial atención a `churn=True`.

- El pipeline evaluado combina `n_estimators=100`, `max_depth=15`, `min_samples_split=20`, `min_samples_leaf=1` y `max_features=0.5`. Estos valores se escogieron mediante comparaciones sucesivas de un parámetro a la vez; no se ha hecho una búsqueda conjunta exhaustiva.
- Las comparaciones de hiperparámetros se hicieron variando un parámetro a la vez. Después se reunió la configuración elegida en un pipeline y se evaluó su Accuracy en entrenamiento y prueba; no se realizó una búsqueda conjunta exhaustiva.
- `X_test` no se usó para seleccionar los parámetros y se utilizó en las secciones 65–75 para evaluar el pipeline elegido. No usar los resultados de prueba para volver a ajustar la configuración.
- La comparación de `n_estimators` favoreció 100 árboles frente a 50, 150, 200 y 250 en Exactitud, Recall y F1 medios de validación.
- En la comparación de `max_features`, `0.5` y `None` tuvieron rendimientos medios muy parecidos; se eligió `0.5` para el pipeline final por su F1 ligeramente mayor y porque considera aproximadamente la mitad de las variables por división.
- No se han ajustado `class_weight` ni el umbral de clasificación. La guía de preguntas y prompts está en `PREGUNTAS_Y_PROMPTS_RANDOMFOREST.md`.
