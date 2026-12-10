from pprint import pprint

from production.src.run_embargos import procesar_embargo


def main():
    documento = {
        "id": "demo-001",
        "nombre_archivo": "embargo_ejemplo",
        "clasificacion": "embargo",
        "texto_ocr": (
            "Se ordena trabar embargo sobre los fondos de "
            "JUAN CARLOS PEREZ, DNI 30123456."
        ),
    }

    resultado = procesar_embargo(documento)

    print("\n=== RESULTADO DEL EMBARGO ===\n")
    pprint(resultado, sort_dicts=False)


if __name__ == "__main__":
    main()