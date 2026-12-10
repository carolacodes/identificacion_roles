from dataclasses import dataclass
from production.src.document_builder import _to_dict, build_document_rows


def test_build_document_rows_conserva_texto_completo():
    texto_completo = (
        "OFICIO COMPLETO. "
        "Se decreta embargo sobre JUAN PEREZ."
    )

    rows = [
        {
            "id": "538118",

            "metadata": {
                "numero_archivo":
                    "1",

                "id":
                    "538118",

                "nombre":
                    "Embargo - usuario",

                "contador_interno":
                    "1",

                "palabra_clave":
                    "dni",

                "categoria":
                    "Datos_Embargado",

                "fragmento":
                    "Embargado JUAN PEREZ",

                "texto_completo":
                    texto_completo,
            },

            "candidates":
                [],
        }
    ]

    documentos = build_document_rows(
        rows
    )

    assert (
        len(documentos)
        == 1
    )

    assert (
        documentos[0][
            "texto_completo"
        ]
        == texto_completo
    )


def test_build_document_rows_recupera_texto_completo_de_otra_fila():
    texto_completo = (
        "Texto completo del documento."
    )

    rows = [
        {
            "id": "doc-1",

            "metadata": {
                "numero_archivo":
                    "1",

                "id":
                    "doc-1",

                "fragmento":
                    "Primer fragmento",
            },

            "candidates":
                [],
        },

        {
            "id": "doc-1",

            "metadata": {
                "numero_archivo":
                    "1",

                "id":
                    "doc-1",

                "fragmento":
                    "Segundo fragmento",

                "texto_completo":
                    texto_completo,
            },

            "candidates":
                [],
        },
    ]

    documentos = build_document_rows(
        rows
    )

    assert (
        len(documentos)
        == 1
    )

    assert (
        documentos[0][
            "texto_completo"
        ]
        == texto_completo
    )

    assert (
        len(
            documentos[0][
                "resultados"
            ]
        )
        == 2
    )


def test_to_dict_soporta_dataclass():
    @dataclass(slots=True)
    class ResultadoPrueba:
        id: str
        nombre: str

    resultado = ResultadoPrueba(
        id="123",
        nombre="Prueba",
    )

    convertido = _to_dict(
        resultado
    )

    assert convertido == {
        "id": "123",
        "nombre": "Prueba",
    }


def test_build_document_rows_postprocessed_real_structure():
    rows = [
        {
            "prediction": {
                "record": {
                    "numero_archivo": "1",
                    "id": "538118",
                    "nombre": "Embargo - usuario",
                    "texto": (
                        "decretado el EMBARGO sobre "
                        "los fondos del demandado"
                    ),
                    "modo_entrada": "fragmentos",
                    "contador_interno": "1",
                    "palabra_clave": "dni",
                    "posicion_inicio": "1787",
                    "posicion_fin": "1790",
                    "inicio_fragmento": "1687",
                    "fin_fragmento": "1810",
                    "metadata": {
                        "categoria":
                            "Datos_Embargado",

                        "texto_completo":
                            "TEXTO COMPLETO DEL DOCUMENTO",
                    },
                },
                "model_id": "gliner2_multi",
                "schema_id":
                    "schema_v7_persona_embargada_fragmentos",
                "threshold": 0.5,
                "schema_type": "structured",
                "architecture": "gliner2",
                "raw_response": {},
                "normalized_items": [],
            },
            "status": "candidato_unico",
            "candidates": [
                {
                    "nombre_embargado":
                        "NAHUEL OSCAR MARQUEZ",

                    "dni_embargado":
                        "33.470.065",
                }
            ],
        }
    ]

    documentos = build_document_rows(
        rows
    )

    assert len(
        documentos
    ) == 1

    documento = documentos[
        0
    ]

    assert (
        documento["id"]
        == "538118"
    )

    assert (
        documento["numero_archivo"]
        == "1"
    )

    assert (
        documento["texto_completo"]
        == "TEXTO COMPLETO DEL DOCUMENTO"
    )

    assert (
        documento[
            "resultados"
        ][0][
            "contador_interno"
        ]
        == "1"
    )

    assert (
        documento[
            "resultados"
        ][0][
            "palabra_clave"
        ]
        == "dni"
    )

    assert (
        documento[
            "resultados"
        ][0][
            "categoria"
        ]
        == "Datos_Embargado"
    )

    assert (
        documento[
            "resultados"
        ][0][
            "fragmento"
        ]
        == (
            "decretado el EMBARGO sobre "
            "los fondos del demandado"
        )
    )

    assert (
        documento[
            "resultados"
        ][0][
            "candidates"
        ][0][
            "nombre_embargado"
        ]
        == "NAHUEL OSCAR MARQUEZ"
    )


def test_build_document_rows_no_mezcla_documentos():
    rows = [
        {
            "prediction": {
                "record": {
                    "numero_archivo": "1",
                    "id": "doc-1",
                    "nombre": "Embargo 1",
                    "texto": "Fragmento 1",
                    "modo_entrada": "fragmentos",
                    "contador_interno": "1",
                    "palabra_clave": "dni",
                    "metadata": {},
                }
            },
            "status": "candidato_unico",
            "candidates": [],
        },
        {
            "prediction": {
                "record": {
                    "numero_archivo": "2",
                    "id": "doc-2",
                    "nombre": "Embargo 2",
                    "texto": "Fragmento 2",
                    "modo_entrada": "fragmentos",
                    "contador_interno": "1",
                    "palabra_clave": "dni",
                    "metadata": {},
                }
            },
            "status": "candidato_unico",
            "candidates": [],
        },
    ]

    documentos = build_document_rows(
        rows
    )

    assert len(
        documentos
    ) == 2

    ids = {
        documento["id"]
        for documento
        in documentos
    }

    assert ids == {
        "doc-1",
        "doc-2",
    }


def test_build_document_rows_conserva_contexto_embargado():
    contexto_embargado = (
        "Este es un contexto más amplio del documento "
        "que contiene información adicional sobre el embargado."
    )

    rows = [
        {
            "prediction": {
                "record": {
                    "numero_archivo": "1",
                    "id": "538118",
                    "nombre": "Embargo - usuario",
                    "texto": (
                        "Embargado: JUAN CARLOS PEREZ "
                        "DNI 30111222."
                    ),
                    "modo_entrada": "fragmentos",
                    "contador_interno": "1",
                    "palabra_clave": "dni",
                    "metadata": {
                        "categoria":
                            "Datos_Embargado",

                        "contexto_embargado":
                            contexto_embargado,

                        "palabra_clave_contexto":
                            "embargado",

                        "texto_completo":
                            "Texto completo del documento.",
                    },
                }
            },
            "status": "candidato_unico",
            "candidates": [
                {
                    "nombre_embargado":
                        "JUAN CARLOS PEREZ",

                    "dni_embargado":
                        "30111222",
                }
            ],
        }
    ]

    documentos = build_document_rows(
        rows
    )

    assert len(
        documentos
    ) == 1

    resultado = (
        documentos[0][
            "resultados"
        ][0]
    )

    assert (
        resultado[
            "contexto_embargado"
        ]
        == contexto_embargado
    )

    assert (
        resultado[
            "palabra_clave_contexto"
        ]
        == "embargado"
    )


def test_build_document_rows_contexto_embargado_no_modifica_fragmento():
    fragmento = (
        "Embargado: JUAN CARLOS PEREZ "
        "DNI 30111222."
    )

    contexto_embargado = (
        "En los autos caratulados se ordena trabar embargo "
        "sobre los fondos pertenecientes a JUAN CARLOS PEREZ "
        "DNI 30111222, hasta cubrir las sumas reclamadas."
    )

    rows = [
        {
            "prediction": {
                "record": {
                    "numero_archivo": "1",
                    "id": "doc-1",
                    "nombre": "Embargo - usuario",
                    "texto": fragmento,
                    "modo_entrada": "fragmentos",
                    "contador_interno": "1",
                    "palabra_clave": "dni",
                    "metadata": {
                        "categoria":
                            "Datos_Embargado",

                        "contexto_embargado":
                            contexto_embargado,

                        "palabra_clave_contexto":
                            "embargo",
                    },
                }
            },
            "status": "candidato_unico",
            "candidates": [],
        }
    ]

    documentos = build_document_rows(
        rows
    )

    resultado = (
        documentos[0][
            "resultados"
        ][0]
    )

    assert (
        resultado[
            "fragmento"
        ]
        == fragmento
    )

    assert (
        resultado[
            "contexto_embargado"
        ]
        == contexto_embargado
    )

    assert (
        resultado[
            "fragmento"
        ]
        != resultado[
            "contexto_embargado"
        ]
    )
