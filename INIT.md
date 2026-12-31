# INIT — ClienteAlerta, demo local

## Objetivo

Aplicación web de demostración para explorar el riesgo general de abandono de clientes de telefonía usando el pipeline Random Forest existente. El modelo no calcula si un cliente se dará de baja en semanas o meses y sus puntuaciones deben tratarse como demostración, no como una estimación validada para una operadora.

## Interfaz

- Mantener la portada y el estilo moderno existente, con tres vistas: Inicio, Análisis de clientes y Estadísticas.
- Permitir analizar datos desde Excel/CSV o completar un formulario manual.
- El formulario manual reúne identidad, contacto y las variables de servicio que usa el modelo.
- Estadísticas: totales y porcentajes por riesgo bajo, medio y alto; al pulsar una categoría se puede buscar y abrir las fichas guardadas.
- La ficha muestra datos de contacto, capturas de variables de servicio e historial de predicciones.
- Proporcionar una plantilla Excel con encabezados en español y mantener compatibilidad con los encabezados en inglés.
- La aplicación es local y no tiene usuarios ni contraseñas.

## Datos del modelo

El artefacto random_forest_churn.joblib recibe 14 variables: antigüedad de cuenta, mensajes de buzón de voz, minutos y llamadas de día/tarde/noche/internacionales, llamadas al servicio al cliente, código de estado y dos indicadores de plan. Los datos personales no se pasan al pipeline.

Los niveles definitivos son bajo <30 %, medio 30–70 % (ambos incluidos) y alto >70 %. Los umbrales son 0.30 y 0.70. El modelo clasifica riesgo general, sin horizonte ni fecha prevista.

## Persistencia SQLite

La base de datos local app/data/clientealerta_demo.db contiene cuatro tablas:

1. customers: identidad, contacto, número externo opcional, estado y fecha de baja.
2. customer_snapshots: una captura fechada de las 14 variables de servicio.
3. analysis_runs: fecha, artefacto, versión, origen, umbrales y horizonte general.
4. predictions: puntuación y categoría, vinculadas al análisis y a la captura.

### Reglas

- Nombre, apellidos, teléfono y correo son necesarios para guardar una ficha; el número de cliente de la compañía puede faltar. El ID interno es automático.
- El alta manual guarda perfil, captura y predicción en un solo envío.
- Un archivo con identidad incompleta se analiza temporalmente y esa fila no se guarda. Un archivo con variables del modelo inválidas o números externos duplicados se rechaza sin cambios parciales.
- Si no se indica número de compañía, la aplicación coteja teléfono/correo. Pide confirmación antes de actualizar una ficha coincidente.
- Al importar una ficha ya conocida se actualizan los datos de contacto y se crea una nueva captura fechada; se conserva el historial.
- Las bajas se pueden guardar con fecha, pero no reciben una predicción activa.
- No se conserva el fichero Excel original.
- La base inicial contiene datos sintéticos para probar el modelo y la interfaz.

## Búsqueda y administración de clientes

En Estadísticas hay un buscador por teléfono, correo, nombre, apellido, número de cliente externo o nombre completo. Busca coincidencias parciales y admite texto con acentos/mayúsculas distintas. Los resultados incluyen contacto, estado y la predicción vigente más reciente.

Para grupos se muestran cantidad de coincidencias, activos, bajas, puntuación media y cantidad/porcentaje por nivel. Solo se calculan estadísticas de riesgo con clientes activos que tengan una puntuación vigente; las bajas se cuentan aparte y cada persona se cuenta una sola vez.

Cada resultado permite modificar la ficha en línea o eliminarla individualmente. La edición permite cambiar datos personales, las 14 variables del modelo, estado y fecha de baja. Al cambiar variables del servicio, se ve una vista previa sin persistencia. Guardar crea una captura y una predicción nuevas si cambió el servicio y conserva el historial. Para reactivar una baja, la web requiere pulsar Recalcular riesgo por separado.

Antes de guardar se validan duplicados de teléfono, correo y número de cliente. La eliminación permanente requiere dos confirmaciones y borra capturas/predicciones relacionadas.

La tabla customers mantiene risk_stale para indicar una ficha activa reactivada o pendiente de recalcular; su puntuación anterior no aparece como vigente.

## Ejecución

Desde Ubuntu/WSL, en la carpeta del proyecto, activa el entorno virtual, instala app/requirements.txt y ejecuta: uvicorn app.main:app --reload --host 127.0.0.1 --port 8000. Abre http://127.0.0.1:8000.

La base local no se debe exponer a Internet ni alimentar con datos reales de clientes. Para un despliegue público harían falta autenticación, controles de acceso, protección de datos y validación del modelo con datos propios.

## Estado de arquitectura

- Fase 0 completada: suite de referencia con pytest; las pruebas de escritura usan bases SQLite temporales.
- Fase 1 completada: creado `app/domain/` con `Customer`, `ServiceSnapshot`, `AnalysisRun`, `Prediction`, `CustomerStatus`, `RiskProbability`, `RiskLevel` y `DomainError`.
- `RiskLevel` es el único lugar que clasifica probabilidades. `AnalysisRun` fija los cortes definitivos en 0.30 y 0.70 y el horizonte en `general`.
- Fase 2.1 completada: DTO en `app/application/dto.py`, contratos `Protocol` en `app/application/ports/` y `CustomerNotFoundError` en `app/application/exceptions.py`.
- Fase 2 completada en Application: DTO, errores, cinco Ports y casos de uso para consulta, análisis/predicción y gestión de clientes. Las implementaciones están agrupadas en `customer_queries/`, `customer_analysis/` y `customer_management/` dentro de `app/application/use_cases/`.
- Guías de auditoría: `app/domain/README.md`, `app/application/README.md`, `app/application/ports/README.md` y `app/application/use_cases/README.md`.
- Domain y Application no importan FastAPI/SQLite/Pandas/Scikit-learn/Joblib en sus módulos de dominio, contratos y casos de uso. La nueva arquitectura aún no está conectada a producción ni cuenta con adaptadores concretos.
- Estado actual: 142 pruebas superadas y 0 fallidas en la suite completa. Las pruebas usan dobles o bases temporales según corresponda; no deben modificar la base real.
- Los módulos raíz de compatibilidad de `use_cases` se eliminaron. Los consumidores deben importar desde las carpetas funcionales. `use_cases/__init__.py` conserva las reexportaciones de los tres casos de consulta.
- `main.py`, `database.py`, el modelo, el esquema y los datos SQLite, endpoints y frontend no se cambiaron en la reorganización de casos de uso.
- **Punto de partida siguiente:** leer `MEMORIA_PROYECTO.md` y las guías Markdown de Domain/Application. La siguiente fase requiere acordar qué se quiere conectar o implementar; revisar primero los contratos actuales. No asumir que Application ya está conectada a producción ni modificar infraestructura sin instrucción.
