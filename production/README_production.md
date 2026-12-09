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

## Instalación

Desde la raíz de `identificacion_roles`, con Python (entorno probado: 3.13.1 en Windows):

```powershell
python -m pip install -r production/requirements.txt
```

Para ejecutar pruebas:

```powershell
python -m pip install -r production/requirements-dev.txt
```

Dependencias directas de producción: `gliner2[local]`, `PyYAML`. Desarrollo: `pytest`. El modelo `fastino/gliner2-multi-v1` puede requerir descarga inicial. Se utiliza CPU por defecto. La instalación reducida aún no fue comprobada en un entorno virtual limpio; `pip check` no detectó conflictos en el entorno existente.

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

| Parámetro | Embargos | Oficios |
|---|---|---|
| Palabras clave | `palabras_clave.txt` | `palabras_clave_solicitud.txt` |
| Contexto | `palabras_contexto.txt` | No configurado |
| Fragmentos principales | Primero | Todos |
| Modelo | `fastino/gliner2-multi-v1` | Igual |
| Esquema | `schema_v7_persona_embargada_fragmentos` | `schema_v1_persona_objeto_oficio_fragmentos` |
| Threshold general | 0.50 | 0.50 |
| Nombre y rol | 0.50 | 0.50 |
| DNI y CUIT/CUIL | 0.50 | 0.30 |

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
├── tests/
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

| Componente | Aprobadas | Total |
|---|---:|---:|
| Configuración | 2 | 2 |
| Extractor | 18 | 20 |
| Adaptador | 7 | 7 |
| Consolidación embargos | 30 | 30 |
| Consolidación oficios | 30 | 30 |
| Agrupación | 7 | 7 |
| GLiNER pipeline | 26 | 26 |
| Pipeline integral | 27 | 27 |
| Postprocesamiento | 6 | 6 |
| Ejecutor embargos | 11 | 11 |
| Ejecutor oficios | 10 | 10 |
| Esquemas | 3 | 3 |
| Thresholds | 4 | 4 |
| **Total** | **181** | **183** |

Ejecución conjunta final: 2.14 segundos, dos fallos conocidos del extractor. Las pruebas unitarias de inferencia utilizan modelos simulados.

### Integración con modelo real (casos sintéticos)

```powershell
python -m production.tests.integration.run_integracion --tipo embargos
python -m production.tests.integration.run_integracion --tipo oficios
```

| Tipo | Coinciden con lo esperado | Suficientes | Insuficientes | Errores |
|---|---:|---:|---:|---:|
| Embargos | 12/12 | 8 | 4 | 0 |
| Oficios | 11/12 | 7 | 5 | 0 |

El caso de persona jurídica en oficios no coincidió: GLiNER2 extrajo CUIT pero no nombre, por lo que se descartó. Los casos de conflicto sintéticos verifican insuficiencia, no todas las identidades.

### Regresión histórica

| Tipo / modalidad | Documentos | Coincidencia integral | Candidatos iguales | Personas iguales | Decisiones iguales | Suficientes | Errores |
|---|---:|---:|---:|---:|---:|---:|---:|
| Embargos, fragmentos históricos | 80 | 78 | 80 | 78 | 79 | 70 | 0 |
| Embargos, pipeline completo | 80 | 0 | 76 | 76 | 75 | 69 | 0 |
| Oficios, solo consolidación | 80 | 80 | 80 | 80 | 80 | 64 | 0 |
| Oficios, fragmentos históricos | 5 | 5 | 5 | 5 | 5 | 5 | 0 |
| Oficios, pipeline completo | 5 | 5 | 5 | 5 | 5 | 5 | 0 |

La comparación histórica mide equivalencia con resultados previos, no exactitud contra un gold independiente. En embargos, los fragmentos del pipeline integral no coincidieron exactamente con la referencia, aunque 76/80 documentos conservaron las personas. En la regresión controlada hubo dos diferencias de consolidación asociadas a la validación local de identificadores. En oficios se validó la consolidación de los 80 documentos y se limitó la inferencia real a cinco por costo temporal. La comparación de decisiones de oficios considera estado, suficiencia y conflictos de identidad, no los nuevos campos de diagnóstico.

### Comprobación final después de la limpieza

```powershell
python -m production.tests.regression.run_regression_pipeline --tipo embargos --limite 5
python -m production.tests.regression.run_regression_pipeline --tipo oficios --limite 5
```

| Métrica | Embargos | Oficios |
|---|---:|---:|
| Documentos | 5 | 5 |
| Errores | 0 | 0 |
| Suficientes | 5 | 5 |
| Fragmentos iguales | 0 | 5 |
| Candidatos iguales | 5 | 5 |
| Predicciones exactas | 0 | 5 |
| Personas iguales | 5 | 5 |
| Decisiones iguales | 5 | 5 |
| Coincidencia integral | 0 | 5 |

Para repetir la regresión controlada usar `run_regression_gliner` en lugar de `run_regression_pipeline`; admite `--limite` y `--solo-consolidacion`. Las referencias locales deben colocarse en `tests/regression/baseline/{embargos,oficios}/` con nombres `predicciones_por_documento.json` y `consolidacion.json`. Las pruebas de integración y regresión sí generan archivos de diagnóstico bajo `tests/outputs/`.

## Limitaciones y mejoras pendientes

1. **Recorte del extractor:** dos pruebas (`test_multiples_fragmentos` de embargos y oficios) fallan porque el ajuste de límites puede excluir la palabra clave y el identificador. Ejemplo sintético: `JUAN CARLOS PEREZ, DNI 30123456.\n` seguido de texto neutral repetido; el primer fragmento obtenido es `Texto neutral. Texto neutral.`. Se conserva el extractor original. Se recomienda al responsable verificar la invariante `inicio_fragmento <= posicion_inicio < posicion_fin <= fin_fragmento` y preservar la coincidencia al ajustar límites.
2. **Embargos:** la validación local de identificadores puede rechazar asociaciones válidas cuando hay separadores o interrupciones OCR. La selección del primer fragmento puede omitir personas presentes en otros fragmentos.
3. **Oficios:** la consolidación actual puede aceptar identificadores alejados, no fusiona necesariamente grupos con DNI y CUIT compatibles y descarta candidatos sin identificador válido. La detección de conflictos se centra en DNI. Se conservó la lógica validada y se enriquecieron las evidencias y motivos de insuficiencia.
4. **Modelo:** la advertencia de SDPA en DeBERTa activa el fallback a `eager`; no impidió las ejecuciones realizadas. La velocidad de inferencia en CPU depende del documento; oficios fue más lento en las pruebas.
5. **Alcance:** no se validaron concurrencia, instalación limpia, rendimiento bajo carga ni inferencia histórica completa de los 80 oficios. La salida final de integración aún debe acordarse. Los resultados no sustituyen revisión humana en decisiones jurídicas.

## Privacidad y control de versiones

No incorporar documentos legales históricos ni resultados con datos personales al repositorio. `production/.gitignore` excluye `tests/regression/baseline/`, `tests/outputs/`, cachés y archivos de entorno. Si ya están rastreados, deben retirarse del índice de Git de forma controlada; ignorarlos no elimina el historial previo. Los ejemplos de este README son sintéticos.

## Estado

Implementación funcional validada en el entorno existente, con las limitaciones documentadas. No se requiere modificar el código para reproducir el flujo probado; queda pendiente la definición del contrato definitivo de salida y la validación del entorno de despliegue.
