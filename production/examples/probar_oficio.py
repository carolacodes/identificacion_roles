from pprint import pprint

from production.src.run_oficios import procesar_oficio


def main():
    documento = {
        "id": "demo-002",
        "nombre_archivo": "oficio_ejemplo",
        "clasificacion": "solicitud",
        "texto_ocr": (
            "Se solicita informar los datos de "
            "JUAN CARLOS PEREZ, DNI 30123456."
        ),
    }

    resultado = procesar_oficio(documento)

    print("\n=== RESULTADO DEL OFICIO ===\n")
    pprint(resultado, sort_dicts=False)


if __name__ == "__main__":
    main()