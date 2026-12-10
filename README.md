# Guía de instalación y uso — Identificación de roles

Este módulo permite identificar personas objeto de embargo o de solicitud de información en documentos jurídicos. Recibe el texto de un documento y devuelve los resultados en memoria, como un diccionario de Python.

## 1. Instalación

Requisitos: Python 3.13 (versión probada: 3.13.1 en Windows), acceso al repositorio y conexión a Internet para instalar las dependencias y descargar el modelo si todavía no está disponible en caché.

Descargar únicamente la rama `produccion`, destinada al equipo integrador:

```powershell
git clone --branch produccion --single-branch https://github.com/carolacodes/identificacion_roles.git
cd identificacion_roles
```

La rama conserva la carpeta `production/` completa. Ejecutar los comandos desde la raíz del repositorio (`identificacion_roles/`), no desde dentro de `production/`.

Se recomienda crear un entorno virtual independiente:

```powershell
py -3.13 -m venv .venv
& ".\.venv\Scripts\Activate.ps1"
```

Desde la raíz del repositorio, instalar las dependencias:

```powershell
python -m pip install -r production/requirements.txt
python -m pip check
```

El archivo instala `gliner2[local]==2.0.0` y `PyYAML`, junto con sus dependencias. No es necesario instalar las dependencias de desarrollo para utilizar el módulo. Se utiliza CPU por defecto.

Si se integra en un entorno Python existente, instalar las mismas dependencias en ese entorno, verificando previamente que sean compatibles con las del sistema.

## 2. Comprobar que funciona

Desde la raíz del repositorio:

```powershell
python -m production.examples.probar_embargo
python -m production.examples.probar_oficio
```

Cada ejemplo procesa un documento sintético y muestra el resultado completo en la terminal. Ambos deberían devolver `estado: RESUELTO` y `suficiente: True` en la consolidación.

La primera ejecución puede demorar debido a la descarga e inicialización del modelo `fastino/gliner2-multi-v1`. Pueden aparecer advertencias de las bibliotecas de IA que no impiden la ejecución.

## 3. Integración con el sistema existente

El módulo se utiliza directamente desde Python, sin necesidad de iniciar un servidor ni realizar peticiones HTTP.

Para incorporar el módulo al sistema existente, copiar o incorporar la carpeta `production/` de la rama `produccion`. Mantenerla completa, incluyendo sus configuraciones y el extractor de fragmentos, en una ubicación desde la cual el sistema pueda importar el paquete `production` (por ejemplo, junto al script que lo utiliza). Si ya existe un paquete con ese nombre, será necesario resolver esa colisión antes de integrarlo.

### Procesar un embargo

```python
from production.src.run_embargos import procesar_embargo

documento = {
    "id": "demo-001",
    "nombre_archivo": "embargo_ejemplo",
    "clasificacion": "embargo",
    "texto_ocr": "Se ordena trabar embargo sobre los fondos de JUAN CARLOS PEREZ, DNI 30123456.",
}

resultado = procesar_embargo(documento)
consolidacion = resultado["consolidacion"]
print(consolidacion["personas_embargadas"])
```

### Procesar un oficio

```python
from production.src.run_oficios import procesar_oficio

documento = {
    "id": "demo-002",
    "nombre_archivo": "oficio_ejemplo",
    "clasificacion": "solicitud",
    "texto_ocr": "Se solicita informar los datos de JUAN CARLOS PEREZ, DNI 30123456.",
}

resultado = procesar_oficio(documento)
consolidacion = resultado["consolidacion"]
print(consolidacion["personas_objeto_oficio"])
```

### Datos de entrada

| Campo            | Descripción                                                             |
| ---------------- | ----------------------------------------------------------------------- |
| `id`             | Identificador del documento en el sistema.                              |
| `nombre_archivo` | Nombre del documento. También admite `nombre`.                          |
| `clasificacion`  | Clasificación del documento (opcional).                                 |
| `texto_ocr`      | Texto del documento previamente extraído mediante OCR u otro mecanismo. |

También se admiten `texto_limpio` y `texto`, en ese orden de prioridad después de `texto_ocr`. Se utiliza el primer campo presente, incluso si está vacío. Para indicar otro campo explícitamente, utilizar `procesar_embargo(documento, campo_texto="mi_campo")` o su equivalente para oficios.

El módulo no recibe archivos PDF directamente ni realiza OCR. El sistema integrador debe proporcionar el texto y seleccionar la función correspondiente; la clasificación no selecciona automáticamente el ejecutor.

## 4. Utilizar el resultado

Ambas funciones devuelven un diccionario con cuatro claves:

| Clave                   | Contenido                                                                       |
| ----------------------- | ------------------------------------------------------------------------------- |
| `tipo_documento`        | Embargos u oficios.                                                             |
| `extraccion_fragmentos` | Fragmentos seleccionados y sus metadatos.                                       |
| `gliner`                | Entidades detectadas por el modelo.                                             |
| `consolidacion`         | Resultado final, personas identificadas, evidencias y motivos de insuficiencia. |

Para la integración habitual se recomienda consumir `resultado["consolidacion"]`.

| Campo de consolidación   | Descripción                                                   |
| ------------------------ | ------------------------------------------------------------- |
| `estado`                 | `RESUELTO`, `RESUELTO_MULTIPLE` o `NO_RESUELTO`.              |
| `suficiente`             | Indica si la consolidación considera suficiente el resultado. |
| `requiere_revision`      | Indica si se detectaron motivos de revisión manual.           |
| `motivos_insuficiencia`  | Motivos por los que el resultado es insuficiente.             |
| `personas_embargadas`    | Lista de personas identificadas en embargos.                  |
| `personas_objeto_oficio` | Lista de personas identificadas en oficios.                   |

Ejemplo de consumo desde el sistema:

```python
from production.src.run_embargos import procesar_embargo
from production.src.run_oficios import procesar_oficio


def identificar_roles(documento, tipo):
    if tipo == "embargos":
        resultado = procesar_embargo(documento)
        clave_personas = "personas_embargadas"
    elif tipo == "oficios":
        resultado = procesar_oficio(documento)
        clave_personas = "personas_objeto_oficio"
    else:
        raise ValueError("Tipo de documento no soportado")

    consolidacion = resultado["consolidacion"]
    return {
        "estado": consolidacion["estado"],
        "suficiente": consolidacion["suficiente"],
        "requiere_revision": consolidacion["requiere_revision"],
        "personas": consolidacion[clave_personas],
        "motivos_insuficiencia": consolidacion["motivos_insuficiencia"],
    }
```

Este adaptador es un ejemplo opcional: el equipo integrador puede definir su propio formato de salida y conservar las evidencias que necesite. Un resultado insuficiente puede contener personas detectadas; no debe interpretarse automáticamente como una identificación confirmada.

## 5. Consideraciones de uso

- Procesar un documento por llamada. Para varios documentos, invocar la función correspondiente de manera secuencial.
- Cada ejecutor reutiliza su instancia del pipeline y carga el modelo cuando necesita procesar fragmentos. No es necesario inicializarlo manualmente.
- Si no se encuentran fragmentos principales, el resultado es `NO_RESUELTO` y `suficiente=False`, sin ejecutar GLiNER2.
- El módulo no genera CSV ni JSON automáticamente. El sistema integrador decide cómo almacenar o utilizar el resultado.
- La instalación y los ejemplos se validaron en un entorno virtual limpio con Windows, Python 3.13.1 y GLiNER2 2.0.0. No se ha validado la ejecución concurrente ni otros sistemas operativos.
- Existe una limitación conocida en el recorte de ciertos fragmentos. Los resultados deben someterse a los controles y revisión humana que correspondan al proceso jurídico.

Para detalles técnicos, configuraciones, pruebas y limitaciones adicionales, consultar `README_production.md`.
