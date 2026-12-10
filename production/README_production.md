# Identificación de roles — Producción

## Objetivo

Identificar personas físicas o jurídicas objeto de embargo o de solicitud de información en documentos legales mediante extracción de fragmentos, GLiNER2 y consolidación contextual. La versión de producción procesa un documento por llamada y devuelve resultados en memoria, sin generar CSV ni JSON automáticamente. El proyecto experimental permanece separado.

## Arquitectura

```text
Documento (dict)
  → Extracción de fragmentos
  → Adaptación a InputRecord
  → GLiNER2 + postprocesamiento
  → Agrupación por documento
  → Consolidación de identidades
  → Resultado integral (dict)
```

Si no existen fragmentos principales, se omite GLiNER2 y se consolida una lista vacía de resultados: `NO_RESUELTO`, `suficiente=False`. No se activa revisión manual por la sola ausencia de fragmentos.

### Estructura modular de producción

La solución separa las responsabilidades de cada componente y conserva el extractor original como un módulo independiente.

| Directorio                           | Responsabilidad                                                                              |
| ------------------------------------ | -------------------------------------------------------------------------------------------- |
| `config/`                            | Configuraciones centralizadas de extracción de fragmentos, modelos, esquemas y experimentos. |
| `extraccion_fragmento_embargo_prod/` | Módulo original de extracción de fragmentos, conservado sin modificar su lógica.             |
| `src/`                               | Módulos de adaptación, inferencia, consolidación y orquestación.                             |
| `examples/`                          | Ejemplos de ejecución manual.                                                                |
| `tests/`                             | Pruebas unitarias, de integración y regresión.                                               |

### Responsabilidad de cada módulo de `src/`

| Archivo                                   | Responsabilidad                                                                                   |
| ----------------------------------------- | ------------------------------------------------------------------------------------------------- |
| `config_loader.py`                        | Cargar las configuraciones YAML.                                                                  |
| `fragment_extractor.py`                   | Integrar y ejecutar el extractor original de fragmentos.                                          |
| `fragment_adapter.py`                     | Adaptar los fragmentos al formato de entrada de GLiNER2.                                          |
| `data_loader.py`                          | Definir la estructura de entrada `InputRecord`.                                                   |
| `model_loader.py`                         | Cargar el modelo de IA mediante `AutoExtractor`, con fallback a `GLiNER2`.                        |
| `schema_builder.py`                       | Construir los esquemas de extracción.                                                             |
| `thresholds.py`                           | Aplicar los umbrales de confianza configurados.                                                   |
| `inference.py`                            | Ejecutar la inferencia del modelo.                                                                |
| `postprocess.py`                          | Procesar las predicciones de GLiNER2.                                                             |
| `document_builder.py`                     | Agrupar los resultados por documento.                                                             |
| `gliner_pipeline.py`                      | Coordinar la carga del modelo, los esquemas, la inferencia, el postprocesamiento y la agrupación. |
| `consolidacion_embargos_v2.py`            | Consolidar las identidades en embargos.                                                           |
| `consolidacion_oficios_nuevas_version.py` | Consolidar las identidades en oficios.                                                            |
| `pipeline.py`                             | Orquestar el flujo completo de procesamiento.                                                     |
| `run_embargos.py`                         | Exponer la función pública `procesar_embargo()`.                                                  |
| `run_oficios.py`                          | Exponer la función pública `procesar_oficio()`.                                                   |

### Comunicación entre módulos

```mermaid
flowchart TD
    A[run_embargos.py] --> C[pipeline.py]
    B[run_oficios.py] --> C
    C --> D[fragment_extractor.py]
    D --> E[Extractor original: ExtraccionFragmento.extraer]
    E --> F[fragment_adapter.py]
    F --> G{Hay fragmentos principales?}
    G -->|Sí| H[gliner_pipeline.py]
    G -->|No| I[Resultados GLiNER vacíos]
    H --> J{Tipo de documento}
    I --> J
    J -->|Embargos| K[Consolidación embargos V2]
    J -->|Oficios| L[Consolidación oficios]
    K --> M[Resultado integral en memoria: dict]
    L --> M
```

`pipeline.py` coordina las etapas y selecciona la consolidación correspondiente al tipo de documento. `fragment_extractor.py` importa las clases originales `ExtraccionFragmento` y `ExtractorConfig`, inicializa el extractor con los archivos de configuración y llama a `extractor.extraer(texto)`. No reemplaza el algoritmo original. El adaptador transforma los fragmentos principales en registros `InputRecord` para GLiNER2, conservando los metadatos necesarios.

### Ventajas de la modularización

- **Mantenibilidad:** permite modificar la consolidación sin modificar el extractor, siempre que se mantengan los contratos entre módulos.
- **Reutilización:** embargos y oficios comparten los módulos de adaptación e inferencia.
- **Configurabilidad:** los parámetros de extracción e inferencia pueden ajustarse mediante los archivos YAML.
- **Testabilidad:** permite probar los componentes de forma independiente y también el flujo integral.
- **Integración:** un sistema externo puede utilizar las dos funciones públicas sin ejecutar manualmente las etapas internas.
- **Separación de responsabilidades:** el extractor original se conserva separado de la lógica de identificación de roles.

### Tipo de arquitectura y acoplamiento

La implementación utiliza una arquitectura modular monolítica: los módulos tienen responsabilidades diferenciadas, pero se ejecutan dentro del mismo proceso de Python y mantienen dependencias entre sí. No son microservicios ni requieren comunicación mediante APIs HTTP. Esta organización simplifica la integración y permite intercambiar datos en memoria sin generar archivos intermedios. No implica un desacoplamiento completo ni garantiza que los componentes puedan sustituirse sin adaptar sus interfaces.

## Instalación

Desde la raíz de `identificacion_roles`, con Python (entorno probado: 3.13.1 en Windows):

```powershell
python -m pip install -r production/requirements.txt
```

Para ejecutar pruebas:

```powershell
python -m pip install -r production/requirements-dev.txt
```

Dependencias directas de producción (`requirements.txt`):

```text
gliner2[local]==2.0.0
PyYAML
```

Dependencias de desarrollo (`requirements-dev.txt`):

```text
-r requirements.txt
pytest
```

El modelo `fastino/gliner2-multi-v1` puede requerir descarga inicial. Se utiliza CPU por defecto.

### Carga del modelo y compatibilidad

`model_loader.py` importa el paquete `gliner2` y comprueba si `AutoExtractor` está disponible. Si esta clase no existe o falla su carga, intenta `GLiNER2.from_pretrained`. Si ambos mecanismos fallan, informa el error mediante `ModelLoaderError`. El dispositivo configurado se transmite a ambos métodos mediante `map_location`.

Se fija GLiNER2 en 2.0.0, versión validada con el modelo real. El fallback se comprobó mediante pruebas unitarias simuladas; esto no certifica compatibilidad real con GLiNER2 1.3.x.

### Validación en un entorno virtual limpio

El 10/12/2026 se creó un entorno independiente con Windows y Python 3.13.1, sin modificar el entorno original:

```powershell
py -3.13 -m venv C:\venvs\identroles_clean
& "C:\venvs\identroles_clean\Scripts\Activate.ps1"
python -m pip install --upgrade pip
python -m pip install -r production/requirements.txt
python -m pip check
python -m production.examples.probar_embargo
python -m production.examples.probar_oficio
python -m pip install -r production/requirements-dev.txt
python -m pytest production/tests -v
```

| Dependencia  | Versión instalada y probada |
| ------------ | --------------------------- |
| Python       | 3.13.1                      |
| GLiNER2      | 2.0.0                       |
| PyYAML       | 6.0.4                       |
| PyTorch      | 2.15.0                      |
| Transformers | 4.57.6                      |
| PEFT         | 0.22.0                      |
| pytest       | 9.2.0                       |

`pip check` no detectó conflictos. Ambas clases de carga estaban disponibles. Los ejemplos reales de embargos y oficios finalizaron con `RESUELTO`, `suficiente=True`, una persona identificada y sin revisión manual. Las puntuaciones de confianza coincidieron con las del entorno original.

Las 198 pruebas unitarias reprodujeron los resultados del entorno original: 196 aprobadas y dos fallos conocidos del extractor. Tiempo: 2,87 segundos. La prueba valida las dependencias en Windows con Python 3.13.1; puede haberse reutilizado la caché del modelo. Las versiones transitivas de la tabla son las observadas, no restricciones adicionales de instalación.

## Guía rápida de ejecución

### 1. Descargar el repositorio

```bash
git clone https://github.com/carolacodes/identificacion_roles.git
cd identificacion_roles
```

### 2. Instalar las dependencias

Desde la raíz del repositorio:

```bash
python -m pip install -r production/requirements.txt
```

### 3. Ejecutar un ejemplo de embargo

```bash
python -m production.examples.probar_embargo
```

### 4. Ejecutar un ejemplo de oficio

```bash
python -m production.examples.probar_oficio
```

Los ejemplos ejecutan automáticamente el flujo completo:

1. Extracción de fragmentos.
2. Adaptación de los datos.
3. Extracción de entidades mediante GLiNER2.
4. Consolidación de identidades.
5. Presentación del resultado en la terminal.

La primera ejecución puede requerir la descarga del modelo GLiNER2.

### 5. Procesar otro documento

Para utilizar un documento diferente, modificar el diccionario `documento` dentro del archivo correspondiente:

- Embargos: `production/examples/probar_embargo.py`.
- Oficios: `production/examples/probar_oficio.py`.

El campo `texto_ocr` debe contener el texto del documento jurídico que se desea procesar.

Los resultados se devuelven en memoria y se muestran en la terminal. No se generan archivos CSV ni JSON automáticamente.

### Integración con otros sistemas

Los scripts de ejemplo están destinados a la ejecución manual y demostración del sistema.

Para integrar el módulo dentro de otro sistema Python, se recomienda utilizar directamente las funciones `procesar_embargo()` y `procesar_oficio()`, tal como se explica en la siguiente sección.

## Uso

Ejecutar desde la raíz del repositorio (o desde un directorio padre que permita importar `production`).

### Embargos

```python
from pprint import pprint
from production.src.run_embargos import procesar_embargo

documento = {
    "id": "demo-001",
    "nombre_archivo": "embargo_ejemplo",
    "clasificacion": "embargo",
    "texto_ocr": "Se ordena trabar embargo sobre los fondos de JUAN CARLOS PEREZ, DNI 30123456.",
}
resultado = procesar_embargo(documento)
pprint(resultado["consolidacion"])
```

### Oficios

```python
from pprint import pprint
from production.src.run_oficios import procesar_oficio

documento = {
    "id": "demo-002",
    "nombre_archivo": "oficio_ejemplo",
    "clasificacion": "solicitud",
    "texto_ocr": "Se solicita informar los datos de JUAN CARLOS PEREZ, DNI 30123456.",
}
resultado = procesar_oficio(documento)
pprint(resultado["consolidacion"])
```

Ambas funciones reciben `documento`, `campo_texto=None` y `numero_archivo="1"`. La prioridad de campos de texto es `texto_ocr`, `texto_limpio`, `texto`; se utiliza el primer campo presente, incluso si está vacío. Si se indica `campo_texto` y existe, tiene prioridad. `nombre_archivo` admite `nombre` como alternativa. La clasificación no selecciona automáticamente el pipeline: el llamador elige el ejecutor.

Cada ejecutor reutiliza su propia instancia del pipeline. GLiNER2 se inicializa únicamente cuando hay fragmentos que procesar. No se ha validado ejecución concurrente; el uso previsto es secuencial.

## Configuración

| Parámetro              | Embargos                                 | Oficios                                      |
| ---------------------- | ---------------------------------------- | -------------------------------------------- |
| Palabras clave         | `palabras_clave.txt`                     | `palabras_clave_solicitud.txt`               |
| Contexto               | `palabras_contexto.txt`                  | No configurado                               |
| Fragmentos principales | Primero                                  | Todos                                        |
| Modelo                 | `fastino/gliner2-multi-v1`               | Igual                                        |
| Esquema                | `schema_v7_persona_embargada_fragmentos` | `schema_v1_persona_objeto_oficio_fragmentos` |
| Threshold general      | 0.50                                     | 0.50                                         |
| Nombre y rol           | 0.50                                     | 0.50                                         |
| DNI y CUIT/CUIL        | 0.50                                     | 0.30                                         |

El extractor utiliza ventanas de 80 caracteres anteriores y 30 posteriores, distancia máxima de corte y extensión de 50, reducción y agrupación habilitadas. Configuración centralizada en `config/fragmentos.yaml`, `experimentos.yaml`, `modelos.yaml` y `schemas.yaml`.

## Resultado

El retorno contiene cuatro claves:

- `tipo_documento`: embargos u oficios.
- `extraccion_fragmentos`: texto, fragmentos principales y reducidos, posiciones y contexto.
- `gliner`: documento agrupado con candidatos postprocesados, confianza y spans disponibles.
- `consolidacion`: estado, suficiencia, personas, evidencias y motivos de insuficiencia.

Estados: `RESUELTO`, `RESUELTO_MULTIPLE`, `NO_RESUELTO`. El estado y la suficiencia son independientes: un documento con personas detectadas puede ser insuficiente por conflictos. Las personas se encuentran en `personas_embargadas` o `personas_objeto_oficio`, según el ejecutor. El contrato definitivo de salida queda pendiente de definición por el equipo integrador. No se ejecuta automáticamente un fallback al documento completo ni a un LLM.

## Estructura

```text
production/
├── config/                      # Configuraciones YAML
├── extraccion_fragmento_embargo_prod/  # Extractor del compañero, sin cambios
├── src/
│   ├── config_loader.py
│   ├── fragment_extractor.py
│   ├── fragment_adapter.py
│   ├── data_loader.py           # InputRecord
│   ├── model_loader.py
│   ├── schema_builder.py
│   ├── thresholds.py
│   ├── inference.py
│   ├── postprocess.py
│   ├── document_builder.py
│   ├── gliner_pipeline.py
│   ├── consolidacion_embargos_v2.py
│   ├── consolidacion_oficios_nuevas_version.py
│   ├── pipeline.py
│   ├── run_embargos.py
│   └── run_oficios.py
├── examples/
│   ├── __init__.py
│   ├── probar_embargo.py
│   └── probar_oficio.py
├── tests/
│   ├── test_model_loader.py
│   ├── test_*.py
│   ├── integration/
│   └── regression/
├── requirements.txt
├── requirements-dev.txt
└── .gitignore
```

## Validación

### Pruebas unitarias

```powershell
python -m pytest production/tests -v
```

| Componente             | Aprobadas |   Total |
| ---------------------- | --------: | ------: |
| Configuración          |         2 |       2 |
| Extractor              |        18 |      20 |
| Adaptador              |         7 |       7 |
| Consolidación embargos |        30 |      30 |
| Consolidación oficios  |        30 |      30 |
| Agrupación             |         7 |       7 |
| GLiNER pipeline        |        26 |      26 |
| Carga del modelo       |        15 |      15 |
| Pipeline integral      |        27 |      27 |
| Postprocesamiento      |         6 |       6 |
| Ejecutor embargos      |        11 |      11 |
| Ejecutor oficios       |        10 |      10 |
| Esquemas               |         3 |       3 |
| Thresholds             |         4 |       4 |
| **Total**              |   **196** | **198** |

Ejecución conjunta en el entorno limpio: 2,87 segundos, 196/198 pruebas aprobadas (98,99 %), dos fallos conocidos del extractor y ningún fallo nuevo respecto al entorno original. Las pruebas unitarias de inferencia utilizan modelos simulados.

Las 15 pruebas de `test_model_loader.py` cubren carga mediante AutoExtractor, ausencia o fallo de AutoExtractor, fallback, fallo de ambos mecanismos, ausencia del paquete, modelo deshabilitado, identificador nulo o vacío, arquitectura no soportada y transmisión del dispositivo CPU/GPU o predeterminado. La GPU se comprueba mediante simulación, no mediante inferencia real.

### Integración con modelo real (casos sintéticos)

```powershell
python -m production.tests.integration.run_integracion --tipo embargos
python -m production.tests.integration.run_integracion --tipo oficios
```

| Tipo     | Coinciden con lo esperado | Suficientes | Insuficientes | Errores |
| -------- | ------------------------: | ----------: | ------------: | ------: |
| Embargos |                     12/12 |           8 |             4 |       0 |
| Oficios  |                     11/12 |           7 |             5 |       0 |

El caso de persona jurídica en oficios no coincidió: GLiNER2 extrajo CUIT pero no nombre, por lo que se descartó. Los casos de conflicto sintéticos verifican insuficiencia, no todas las identidades.

### Regresión histórica

La referencia histórica de embargos corresponde al **método del primer fragmento** (`solo_primer_fragmento: true`); la de oficios corresponde al método de múltiples fragmentos (`solo_primer_fragmento: false`). En embargos se extrae también el contexto, pero GLiNER2 recibe únicamente el fragmento seleccionado.

| Tipo / modalidad                    | Documentos | Candidatos iguales | Personas iguales | Decisiones iguales | Suficientes | Insuficientes | Errores |
| ----------------------------------- | ---------: | -----------------: | ---------------: | -----------------: | ----------: | ------------: | ------: |
| Embargos, fragmentos históricos     |         80 |                 80 |               78 |                 79 |          70 |            10 |       0 |
| Embargos, pipeline completo (final) |         80 |                 76 |               76 |                 75 |          69 |            11 |       0 |
| Oficios, solo consolidación         |         80 |                 80 |               80 |                 80 |          64 |            16 |       0 |
| Oficios, fragmentos históricos      |          5 |                  5 |                5 |                  5 |           5 |             0 |       0 |
| Oficios, pipeline completo          |          5 |                  5 |                5 |                  5 |           5 |             0 |       0 |

La comparación histórica mide equivalencia con resultados previos, no exactitud contra un gold independiente. En la regresión controlada de embargos hubo dos diferencias de consolidación asociadas a la validación local de identificadores. En oficios se validó la consolidación de los 80 documentos y se limitó la inferencia real a cinco por costo temporal. La comparación de decisiones de oficios considera estado, suficiencia y conflictos de identidad, no los nuevos campos de diagnóstico.

### Comparador de regresión actualizado

Se actualizaron `tests/regression/comparador.py` y `runner.py` para separar las diferencias de contexto y metadatos de las diferencias funcionales, sin modificar los módulos de producción.

- `texto_fragmento_igual`: igualdad del texto de los fragmentos principales.
- `metadatos_fragmento_iguales`: igualdad de palabras clave, categorías, numeración y posiciones.
- `contexto_embargado_igual`: igualdad del contexto y sus palabras clave.
- `fragmentos_iguales`: comparación conjunta de fragmentos y sus metadatos, incluido el contexto.
- `candidatos_iguales`: igualdad de candidatos y fragmentos asociados, sin comparar puntuaciones de confianza.
- `predicciones_exactas`: igualdad estricta de los resultados GLiNER agrupados.
- `personas_iguales`: igualdad de las identidades consolidadas.
- `decisiones_iguales`: igualdad de los campos de decisión evaluados para cada tipo documental.
- `coincidencia_funcional`: igualdad de candidatos, personas y decisiones. Es el nuevo significado de `coincide`.
- `coincidencia_exacta`: igualdad estricta de las dimensiones comparadas; no implica comparar todos los campos de diagnóstico de la consolidación.

### Regresión integral definitiva de embargos — primer fragmento

```powershell
python -m production.tests.regression.run_regression_pipeline --tipo embargos
```

| Métrica                                   | Resultado |  Porcentaje |
| ----------------------------------------- | --------: | ----------: |
| Documentos procesados                     |     80/80 |       100 % |
| Texto del fragmento igual                 |     76/80 |        95 % |
| Metadatos del fragmento iguales           |     76/80 |        95 % |
| Contexto embargado igual                  |      0/80 |         0 % |
| Fragmentos iguales (comparación conjunta) |      0/80 |         0 % |
| Candidatos iguales                        |     76/80 |        95 % |
| Predicciones exactas                      |      0/80 |         0 % |
| Personas iguales                          |     76/80 |        95 % |
| Decisiones iguales                        |     75/80 |     93,75 % |
| **Coincidencia funcional**                | **75/80** | **93,75 %** |
| Coincidencia exacta                       |      0/80 |         0 % |
| Errores de ejecución                      |      0/80 |         0 % |

Tiempo total: **110,583 segundos**, aproximadamente 1,38 segundos por documento, incluida la inicialización del modelo.

La coincidencia exacta es cero porque la referencia histórica no incluía el contexto embargado que ahora se incorpora. Esto no implica que todos los textos de entrada hayan cambiado: 76 de 80 permanecieron iguales. El 93,75 % mide coincidencia funcional con la referencia histórica, no precisión ni exactitud jurídica.

#### Comparación de suficiencia — primer fragmento

| Versión                         | Documentos | Suficientes | Insuficientes | Tasa de suficiencia |
| ------------------------------- | ---------: | ----------: | ------------: | ------------------: |
| Histórica                       |         80 |          71 |             9 |             88,75 % |
| Producción antes de la limpieza |         80 |          69 |            11 |             86,25 % |
| Producción definitiva           |         80 |          69 |            11 |             86,25 % |

La producción conserva los resultados globales anteriores a la limpieza y presenta dos documentos suficientes menos que la referencia histórica (−2,5 puntos porcentuales).

#### Diferencias funcionales identificadas

| Documento (número de archivo) | Origen                                                                                | Histórico    | Producción   |
| ----------------------------- | ------------------------------------------------------------------------------------- | ------------ | ------------ |
| 9                             | El nuevo fragmento incluye nombre e identificador.                                    | Insuficiente | Suficiente   |
| 23                            | Selección de un fragmento de encabezado por coincidencia de palabra clave.            | Suficiente   | Insuficiente |
| 39                            | Cambio de fragmento y rechazo del identificador por validación local.                 | Insuficiente | Insuficiente |
| 54                            | Mismo fragmento; rechazo del identificador por interrupciones OCR y validación local. | Suficiente   | Insuficiente |
| 61                            | Selección de un fragmento de montos por coincidencia de palabra clave.                | Suficiente   | Insuficiente |

Son los mismos cinco casos detectados antes del ajuste del comparador. No se modificaron las reglas del extractor ni de consolidación para esta prueba. Los casos se identifican por número de archivo, sin incluir datos personales.

### Comprobación final después de la limpieza

La regresión definitiva de embargos descrita arriba amplía la comprobación inicial de cinco documentos. Para oficios se mantiene la comprobación de cinco documentos con modelo real:

```powershell
python -m production.tests.regression.run_regression_pipeline --tipo oficios --limite 5
```

En esa comprobación de oficios, realizada antes del ajuste del comparador, los cinco documentos fueron suficientes y coincidieron en fragmentos, candidatos, predicciones exactas, personas y decisiones, sin errores. No se ha repetido la prueba de oficios con las nuevas métricas ni ejecutado la inferencia histórica integral de los 80 oficios.

Para repetir la regresión controlada usar `run_regression_gliner` en lugar de `run_regression_pipeline`; admite `--limite` y `--solo-consolidacion`. Las referencias locales deben colocarse en `production/tests/regression/baseline/{embargos,oficios}/` con nombres `predicciones_por_documento.json` y `consolidacion.json`. Las pruebas de integración y regresión sí generan archivos de diagnóstico bajo `production/tests/outputs/`.

## Limitaciones y mejoras pendientes

1. **Recorte del extractor:** dos pruebas (`test_multiples_fragmentos` de embargos y oficios) fallan porque el ajuste de límites puede excluir la palabra clave y el identificador. Ejemplo sintético: `JUAN CARLOS PEREZ, DNI 30123456.\n` seguido de texto neutral repetido; el primer fragmento obtenido es `Texto neutral. Texto neutral.`. Se conserva el extractor original. Se recomienda al responsable verificar la invariante `inicio_fragmento <= posicion_inicio < posicion_fin <= fin_fragmento` y preservar la coincidencia al ajustar límites.
2. **Embargos:** la validación local de identificadores puede rechazar asociaciones válidas cuando hay separadores o interrupciones OCR. La selección del primer fragmento puede omitir personas presentes en otros fragmentos.
3. **Oficios:** la consolidación actual puede aceptar identificadores alejados, no fusiona necesariamente grupos con DNI y CUIT compatibles y descarta candidatos sin identificador válido. La detección de conflictos se centra en DNI. Se conservó la lógica validada y se enriquecieron las evidencias y motivos de insuficiencia.
4. **Modelo:** la advertencia de SDPA en DeBERTa activa el fallback a `eager`; no impidió las ejecuciones realizadas. También se observaron advertencias no bloqueantes de PEFT sobre el futuro soporte de Transformers y de PyTorch sobre `torch.jit.script`. No se actualizaron dependencias para silenciarlas: GLiNER2 2.0.0 requiere Transformers >=4.38 y <5. La velocidad de inferencia en CPU depende del documento; oficios fue más lento en las pruebas.
5. **Alcance:** no se validaron concurrencia, rendimiento bajo carga, otros sistemas operativos, descarga del modelo con caché vacía, compatibilidad real con GLiNER2 1.3.x ni inferencia histórica completa de los 80 oficios. La instalación limpia sí fue validada en Windows con Python 3.13.1. La salida final de integración aún debe acordarse. Los resultados no sustituyen revisión humana en decisiones jurídicas.

## Privacidad y control de versiones

No incorporar documentos legales históricos ni resultados con datos personales al repositorio. `production/.gitignore` excluye `tests/regression/baseline/`, `tests/outputs/`, cachés y archivos de entorno. Si ya están rastreados, deben retirarse del índice de Git de forma controlada; ignorarlos no elimina el historial previo. Los ejemplos de este README son sintéticos.

## Estado

Implementación funcional validada en el entorno original y en un entorno virtual limpio con Windows, Python 3.13.1 y GLiNER2 2.0.0, con las limitaciones documentadas. Las pruebas históricas descritas corresponden a las ejecuciones previas al ajuste del cargador; tras ese ajuste se repitieron las pruebas unitarias y los dos ejemplos reales, no los lotes históricos. No se requiere modificar el código para reproducir el flujo probado; queda pendiente la definición del contrato definitivo de salida y la validación del entorno de despliegue.
