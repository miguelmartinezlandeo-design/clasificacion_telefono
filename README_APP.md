# ClienteAlerta — demo web

## Qué incluye esta primera entrega

- API FastAPI que carga el pipeline Random Forest guardado en `random_forest_churn.joblib`.
- Portada y tres vistas enlazadas: Inicio, Análisis de clientes y Estadísticas.
- Carga de ficheros CSV y Excel (.xlsx), plantilla en español y formulario con datos personales y variables del modelo.
- Resumen agregado, lista filtrable por nivel de riesgo y ficha con capturas del servicio e historial de predicciones.
- Conjunto de 500 registros sintéticos en `app/data/clientes_prueba_modelo.csv`.
- Base SQLite conectada a la web con fichas, capturas de servicio, análisis y predicciones; incluye 500 clientes ficticios iniciales.

## Ejecutar en Ubuntu/WSL

Desde la raíz del proyecto:

```bash
source .venv/bin/activate
python -m pip install -r app/requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Abre `http://127.0.0.1:8000` en el navegador. La documentación interactiva de la API queda en `http://127.0.0.1:8000/docs`.

## Campos esperados

El pipeline guardado requiere 14 campos: `account length`, `number vmail messages`, los minutos y llamadas de día/tarde/noche/internacionales, `customer service calls`, `state`, `international plan` y `voice mail plan`. La columna `area code` de la muestra se acepta y se descarta porque el pipeline no la utiliza.

Las categorías de plan aceptan `yes/no` o `sí/no`; se normalizan al formato que espera el modelo. El resto de los campos debe contener valores numéricos no negativos.

Los niveles se asignan con puntuaciones de `predict_proba`: bajo <30 %, medio 30–70 % (incluidos ambos extremos) y alto >70 %. Los cortes definitivos son 0.30 y 0.70. El modelo clasifica riesgo general y no predice la fecha ni el plazo de abandono. Fue entrenado con datos de otra compañía, así que los resultados sirven como demostración y requieren validación con datos propios.

## Uso seguro

Esta configuración es para desarrollo local. La API de análisis todavía no tiene autenticación. No expongas el servidor ni cargues datos reales de clientes en una instancia pública hasta añadir acceso autenticado y revisar almacenamiento, privacidad y rendimiento del modelo.

## Base SQLite

La base ya está creada en `app/data/clientealerta_demo.db`. Para inicializarla de nuevo desde el conjunto de demo en una instalación limpia, ejecuta desde la raíz:

```bash
python app/database.py
```

La web guarda fichas completas y sus capturas de servicio junto con las predicciones. Si un archivo no tiene datos personales completos, las filas se analizan temporalmente sin crear fichas. Para coincidir por teléfono o correo se pide confirmación antes de actualizar.

## Fichas y carga de datos

- El formulario manual pide nombre, apellidos, teléfono y correo; el número de cliente de la compañía es opcional.
- La plantilla se descarga desde la pantalla de análisis o en /api/template. Acepta encabezados en español e inglés.
- Los archivos con datos personales completos se guardan en SQLite; los registros incompletos se analizan sin persistirse.
- Si una fila indica que el cliente ya está de baja, se guarda la ficha y su fecha, pero no se calcula una predicción activa.
- Un archivo con valores de modelo inválidos o números de cliente duplicados se rechaza entero.
- La vista de estadísticas permite pulsar cada nivel de riesgo, buscar por nombre o número y abrir los datos de contacto, las capturas del servicio y el historial de puntuaciones.
- La aplicación no incorpora usuarios ni contraseñas en esta demo. Mantén el servidor accesible solo en local y usa únicamente datos sintéticos.

## Buscar y administrar fichas

Desde Estadísticas se puede buscar por teléfono, correo, nombre, apellido, número de cliente o nombre completo. La búsqueda permite coincidencias parciales; en grupos enseña métricas de los clientes activos con puntuación vigente, separa las bajas y muestra cada ficha ordenada por riesgo.

Las fichas se pueden modificar en línea. El cambio de variables del modelo calcula una vista previa sin guardar; Guardar añade una nueva captura y conserva el historial. Al reactivar una baja, se usa el botón Recalcular riesgo para crear una puntuación nueva. El borrado es definitivo, pide dos confirmaciones y elimina el historial relacionado.
