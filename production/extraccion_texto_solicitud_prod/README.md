# Extracción de Texto de Solicitud (`extraccion_texto_solicitud`)

Librería en Python desacoplada e independiente del formato de entrada/salida (CSV, JSON, TXT, APIs, colas, bases de datos) para extraer el fragmento de solicitud judicial a partir de texto plano utilizando un programa DSPy compilado (`*.json`).

- **Caja negra en memoria**: recibe un `str` (o un iterable de `str`), devuelve un `ExtractionResult` inmutable y serializable (`to_dict()`).
- **Separación estricta entre código, configuración y artefacto de modelo**: el paquete no incluye `.env` ni `optimize.json`. Quien importa el módulo provee su propia configuración (por `ExtractorConfig` o `.env`/variables de entorno) y la ruta al JSON optimizado de DSPy que quiera usar.
- **Sin acoplamiento a I/O ni estado global**: nunca lee/escribe archivos de datos, nunca llama a `sys.exit()`, no modifica handlers globales de `logging` y aísla cada instancia con `dspy.context(...)`.

---

## Estructura del Proyecto

```text
extraccion_texto_solicitud_prod/
├── extraccion_texto_solicitud/   # Paquete importable (caja negra)
│   ├── __init__.py               # API pública
│   ├── models.py                 # ExtractorConfig, AnchorConfig, AnchorResult, ExtractionResult (frozen dataclasses)
│   ├── config.py                 # Loader opcional desde variables de entorno / .env del consumidor
│   ├── lm.py                     # Construcción de dspy.LM, ChatAdapter y extracción de tokens
│   ├── program.py                # Signature ExtraerSolicitud, carga de JSON DSPy y limpieza de markers
│   ├── anchoring.py              # Motor puro de alineación OCR (exacto, whitespace, head/tail, fuzzy)
│   └── extractor.py              # Fachada SolicitudExtractor
├── tests/                        # Suite de tests unitarios offline (unittest)
└── requirements.txt              # Dependencias mínimas
```

---

## Instalación

```bash
pip install -r requirements.txt
```

---

## Uso como Módulo (Caja Negra)

### 1. Configuración directa en memoria (recomendado para pipelines y APIs)

```python
from extraccion_texto_solicitud import ExtractorConfig, SolicitudExtractor

config = ExtractorConfig(
    llm_model="qwen/qwen3.5-9b",
    llm_api_base="http://127.0.0.1:1234/v1",
    llm_api_key="lm-studio",
    optimized_json_path="/ruta/a/optimize.json",
)

extractor = SolicitudExtractor(config=config)
resultado = extractor.extract(texto_oficio)

print(resultado.texto_solicitud)
print(resultado.span_inicio, resultado.span_fin)
print(resultado.score_similitud, resultado.es_exacto)
print(resultado.to_dict())
```

### 2. Intercambiar el JSON optimizado de DSPy

Ante nuevas ejecuciones de optimización con DSPy, basta con apuntar al nuevo archivo `.json` sin tocar el paquete:

```python
extractor = SolicitudExtractor(
    config=config,
    json_path="/ruta/a/nuevo_optimizado_v2.json",
)
```

### 3. Configuración desde variables de entorno o `.env` del proyecto consumidor

`from_env()` busca automáticamente `.env` en el directorio de trabajo actual (`Path.cwd() / ".env"`) o toma directamente las variables de entorno del proceso. También podés pasar una ruta explícita con `env_file`.

Ejemplo de `.env` en el proyecto consumidor (servidor local compatible con OpenAI):

```ini
LLM_API_BASE=http://127.0.0.1:1234/v1
LLM_API_KEY=lm-studio
LLM_MODEL=qwen/qwen3.5-9b
LLM_TEMPERATURE=0.0
LLM_MAX_TOKENS=4096
OPTIMIZED_JSON_PATH=optimize.json
FUZZY_ANCHOR_MIN_SCORE=75.0
REQUEST_DELAY_SECONDS=0.0
```

Ejemplo de `.env` para proveedor cloud (ej. OpenAI — dejar `LLM_API_BASE` vacío):

```ini
LLM_API_BASE=
LLM_API_KEY=sk-...
LLM_MODEL=gpt-6-luna
OPTIMIZED_JSON_PATH=optimize.json
```

```python
from extraccion_texto_solicitud import SolicitudExtractor

# Lee .env del directorio actual (CWD) o variables de entorno del sistema
extractor = SolicitudExtractor.from_env()

# O especificando explícitamente el .env y/o el JSON optimizado
extractor = SolicitudExtractor.from_env(
    env_file="/ruta/a/.env",
    json_path="/ruta/a/otro_optimize.json",
)
```

> **Fail-fast**: si faltan `LLM_MODEL` o `OPTIMIZED_JSON_PATH` (y no se pasaron por parámetro), el extractor lanza `ValueError` inmediatamente en lugar de asumir defaults ocultos.

### 4. Procesamiento en lote (streaming)

`extract_batch()` devuelve un generador lazy, por lo que funciona con cualquier fuente de textos (DataFrame, cursor de DB, cola de mensajes, generador) sin cargar todo en memoria:

```python
for resultado in extractor.extract_batch(iterable_de_textos):
    guardar_en_destino(resultado.to_dict())
```

---

## Configuración (`ExtractorConfig` y `AnchorConfig`)

| Parámetro | Tipo | Default | Descripción |
| :--- | :--- | :--- | :--- |
| `llm_model` | `str` | _(requerido)_ | Nombre del modelo (agrega prefijo `openai/` automáticamente cuando hay `llm_api_base` custom sin prefijo). |
| `llm_api_key` | `str \| None` | `None` | Clave de API del proveedor. |
| `llm_api_base` | `str \| None` | `None` | URL base para servidores compatibles con OpenAI. `None` para proveedores cloud oficiales. |
| `optimized_json_path` | `Path \| str \| None` | _(requerido)_ | Ruta al programa DSPy compilado (puede pasarse también vía `json_path` o `OPTIMIZED_JSON_PATH`). |
| `llm_temperature` | `float` | `0.0` | Temperatura de muestreo (`>= 0.0`). |
| `llm_max_tokens` | `int` | `4096` | Máximo de tokens de salida (`> 0`). |
| `llm_reasoning_effort` | `str \| None` | `None` | Nivel de razonamiento opcional para modelos que lo soporten. |
| `anchor` | `AnchorConfig` | `AnchorConfig()` | Parámetros del motor de anclaje (`min_score=75.0`, `anchor_len=80`, `min_long_text_len=160`, `max_internal_gap=1500`). |
| `request_delay_seconds` | `float` | `0.0` | Pausa opcional entre llamadas al LLM. |
| `cache` | `bool` | `False` | Cache interno de `dspy.LM`. |

### Modelo de salida (`ExtractionResult`)

| Campo | Tipo | Descripción |
| :--- | :--- | :--- |
| `texto_solicitud` | `str` | Fragmento extraído (anclado al OCR si `anchor=True`). |
| `span_inicio` / `span_fin` | `int \| None` | Índices de carácter sobre el texto original (`None` si no hubo anclaje). |
| `score_similitud` | `float` | Puntaje de similitud del anclaje (`0.0` a `100.0`). |
| `es_exacto` | `bool` | `True` si el fragmento coincidió de forma exacta (o salvo espacios/saltos de línea). |
| `prompt_tokens` / `completion_tokens` / `total_tokens` | `int` | Consumo de tokens reportado por DSPy/LM. |
| `duration_seconds` | `float` | Tiempo de inferencia en segundos. |

---

## Tests

La suite corre 100% offline (sin llamadas a ningún LLM ni dependencia de archivos externos):

```bash
python -m unittest discover -s tests -v
```
