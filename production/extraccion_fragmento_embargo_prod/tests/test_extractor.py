import os
import unittest

from extraccion_fragmento import ExtraccionFragmento, ExtractorConfig, ResultadoExtraccion

PALABRAS = {
    "Datos_Embargado": ["dni", "cuit"],
    "Montos": ["hasta cubrir la suma"],
}

TEXTO = (
    "Decrétase embargo sobre Juan Pérez, D.N.I. 20.123.456, CUIT 20-20123456-7, "
    "hasta cubrir la suma de $ 150.000. Firmado: Dr. Gómez, Juez. "
    "El titular del DNI deberá presentarse."
)


class ExtraccionFragmentoTest(unittest.TestCase):

    def test_extrae_en_memoria_y_devuelve_resultado_tipado(self):
        extractor = ExtraccionFragmento(PALABRAS, ExtractorConfig(chars_antes=20, chars_despues=20))
        res = extractor.extraer(TEXTO)
        self.assertIsInstance(res, ResultadoExtraccion)
        self.assertTrue(res.tiene_coincidencias)
        for f in res.fragmentos_principales:
            self.assertEqual(TEXTO[f.inicio_fragmento:f.fin_fragmento], f.fragmento)
        self.assertEqual(res.categorias_faltantes, [])

    def test_normaliza_tildes_y_puntos(self):
        extractor = ExtraccionFragmento({"X": ["dni"]}, ExtractorConfig(habilitar_reduccion=False))
        res = extractor.extraer("Documento D.N.I. 123")
        self.assertEqual(len(res.fragmentos_principales), 1)

    def test_reduccion_habilitada_separa_dni_sin_numero(self):
        extractor = ExtraccionFragmento(PALABRAS, ExtractorConfig(chars_antes=10, chars_despues=15,
                                                                  habilitar_agrupacion=False))
        res = extractor.extraer(TEXTO)
        motivos = [f.palabra_reduccion for f in res.fragmentos_reducidos]
        self.assertIn("sin_numero", motivos)

    def test_reduccion_por_patrones(self):
        extractor = ExtraccionFragmento(PALABRAS, ExtractorConfig(chars_antes=10, chars_despues=200,
                                                                  habilitar_agrupacion=False),
                                        palabras_reduccion=["juez"])
        res = extractor.extraer(TEXTO)
        self.assertIn("juez", [f.palabra_reduccion for f in res.fragmentos_reducidos])

    def test_reduccion_deshabilitada_no_reduce_nada(self):
        extractor = ExtraccionFragmento(PALABRAS, ExtractorConfig(habilitar_reduccion=False),
                                        palabras_reduccion=["juez"])
        res = extractor.extraer(TEXTO)
        self.assertEqual(res.fragmentos_reducidos, [])

    def test_agrupacion_fusiona_superpuestos_de_misma_categoria(self):
        cfg_on = ExtractorConfig(chars_antes=50, chars_despues=50, habilitar_reduccion=False)
        cfg_off = ExtractorConfig(chars_antes=50, chars_despues=50, habilitar_reduccion=False,
                                  habilitar_agrupacion=False)
        agrupado = ExtraccionFragmento(PALABRAS, cfg_on).extraer(TEXTO).fragmentos_principales
        individual = ExtraccionFragmento(PALABRAS, cfg_off).extraer(TEXTO).fragmentos_principales
        self.assertLess(len(agrupado), len(individual))
        self.assertTrue(any(" | " in f.palabra_clave for f in agrupado))

    def test_categoria_cero_cero_se_omite(self):
        cfg = ExtractorConfig(chars_por_categoria={"Montos": (0, 0)}, habilitar_reduccion=False)
        res = ExtraccionFragmento(PALABRAS, cfg).extraer(TEXTO)
        self.assertNotIn("Montos", res.categorias_encontradas)
        self.assertIn("Montos", res.categorias_faltantes)

    def test_texto_vacio(self):
        res = ExtraccionFragmento(PALABRAS).extraer("")
        self.assertFalse(res.tiene_coincidencias)
        self.assertEqual(res.categorias_faltantes, ["Datos_Embargado", "Montos"])

    def test_config_invalida(self):
        with self.assertRaises(ValueError):
            ExtractorConfig(chars_antes=-1)
        with self.assertRaises(ValueError):
            ExtraccionFragmento([])

    def test_contexto(self):
        extractor = ExtraccionFragmento(PALABRAS, palabras_clave_contexto=["embargo sobre"])
        res = extractor.extraer(TEXTO)
        self.assertIn("embargo sobre", res.contexto_embargado)
        self.assertEqual(res.palabras_clave_contexto, "embargo sobre")

    def test_extraer_lote(self):
        extractor = ExtraccionFragmento(PALABRAS)
        resultados = list(extractor.extraer_lote([TEXTO, "", None]))
        self.assertEqual(len(resultados), 3)

    def test_cuil_sin_numero_se_reduce(self):
        extractor = ExtraccionFragmento(
            {"Datos_Embargado": ["cuil"]},
            ExtractorConfig(chars_antes=10, chars_despues=30, habilitar_agrupacion=False)
        )
        res = extractor.extraer("El titular con CUIL sin datos numericos presentes.")
        self.assertEqual(len(res.fragmentos_reducidos), 1)
        self.assertEqual(res.fragmentos_reducidos[0].palabra_reduccion, "sin_numero")

    def test_reduccion_con_puntos_dr_y_dra(self):
        extractor = ExtraccionFragmento(
            {"Datos_Embargado": ["dni"]},
            ExtractorConfig(chars_antes=10, chars_despues=50, habilitar_agrupacion=False),
            palabras_reduccion=["dr.", "dra."]
        )
        res = extractor.extraer("DNI 20123456 con intervencion de Dr. Gomez juez.")
        self.assertEqual(len(res.fragmentos_reducidos), 1)
        self.assertIn(res.fragmentos_reducidos[0].palabra_reduccion, ["dr.", "dr", "dra.", "dra"])

    def test_generar_carpeta_ejecucion_evita_colisiones(self):
        import tempfile
        from extraccion_fragmento.cli import generar_carpeta_ejecucion
        with tempfile.TemporaryDirectory() as tmpdir:
            c1 = generar_carpeta_ejecucion(tmpdir)
            c2 = generar_carpeta_ejecucion(tmpdir)
            self.assertNotEqual(c1, c2)
            self.assertTrue(os.path.exists(c1))
            self.assertTrue(os.path.exists(c2))

    def test_cantidad_palabras_clave_en_agrupado_y_sin_agrupar(self):
        texto = "Embargado Juan DNI 20123456, repite DNI 20123456 y CUIT 20-20123456-7."
        cfg_agrupado = ExtractorConfig(chars_antes=50, chars_despues=50, habilitar_reduccion=False,
                                       habilitar_agrupacion=True)
        res_agrupado = ExtraccionFragmento(PALABRAS, cfg_agrupado).extraer(texto)
        self.assertEqual(len(res_agrupado.fragmentos_principales), 1)
        frag = res_agrupado.fragmentos_principales[0]
        self.assertEqual(frag.palabra_clave, "dni | cuit")
        self.assertEqual(frag.cantidad_palabras_clave, 3)

        cfg_individual = ExtractorConfig(chars_antes=50, chars_despues=50, habilitar_reduccion=False,
                                         habilitar_agrupacion=False)
        res_individual = ExtraccionFragmento(PALABRAS, cfg_individual).extraer(texto)
        self.assertEqual(len(res_individual.fragmentos_principales), 3)
        self.assertTrue(all(f.cantidad_palabras_clave == 1 for f in res_individual.fragmentos_principales))

    def test_solo_primer_fragmento_agrupado_mantiene_primero_y_deriva_adicionales(self):
        relleno = " texto neutro " * 20
        texto = (
            "Primer bloque DNI 20123456 y CUIT 20-20123456-7."
            + relleno
            + "Segundo bloque DNI 30999888."
            + relleno
            + "Hasta cubrir la suma de $ 100.000."
        )
        cfg = ExtractorConfig(chars_antes=20, chars_despues=20, habilitar_agrupacion=True,
                              solo_primer_fragmento=True)
        res = ExtraccionFragmento(PALABRAS, cfg).extraer(texto)

        datos_principales = [f for f in res.fragmentos_principales if f.categoria == "Datos_Embargado"]
        montos_principales = [f for f in res.fragmentos_principales if f.categoria == "Montos"]
        self.assertEqual(len(datos_principales), 1)
        self.assertEqual(datos_principales[0].cantidad_palabras_clave, 2)
        self.assertEqual(len(montos_principales), 1)

        self.assertEqual(len(res.fragmentos_reducidos), 1)
        self.assertEqual(res.fragmentos_reducidos[0].palabra_reduccion, "fragmento_adicional")
        self.assertIn("30999888", res.fragmentos_reducidos[0].fragmento)

    def test_solo_primer_fragmento_sin_agrupar_y_sin_reduccion(self):
        texto = "Primero DNI 11111111, luego CUIT 20-22222222-3, hasta cubrir la suma de $ 50."
        cfg = ExtractorConfig(chars_antes=5, chars_despues=15, habilitar_reduccion=False,
                              habilitar_agrupacion=False, solo_primer_fragmento=True)
        res = ExtraccionFragmento(PALABRAS, cfg).extraer(texto)

        datos_principales = [f for f in res.fragmentos_principales if f.categoria == "Datos_Embargado"]
        self.assertEqual(len(datos_principales), 1)
        self.assertEqual(datos_principales[0].palabra_clave, "dni")
        self.assertEqual(len(res.fragmentos_reducidos), 1)
        self.assertEqual(res.fragmentos_reducidos[0].palabra_clave, "cuit")
        self.assertEqual(res.fragmentos_reducidos[0].palabra_reduccion, "fragmento_adicional")

    def test_cli_procesar_csv_cantidad_palabras_y_solo_primer_fragmento(self):
        import csv
        import tempfile
        from extraccion_fragmento.cli import COLUMNAS_EXTRA, COLUMNAS_PRINCIPAL, procesar_csv

        relleno = " relleno " * 25
        doc1 = "Embargado DNI 20123456 y CUIT 20-20123456-7." + relleno + "Otro DNI 30111222."
        doc2 = "Documento sin coincidencias relevantes."

        with tempfile.TemporaryDirectory() as tmpdir:
            ruta_csv = os.path.join(tmpdir, "input.csv")
            ruta_kw = os.path.join(tmpdir, "kw.txt")
            with open(ruta_kw, "w", encoding="utf-8") as f:
                f.write("--Datos_Embargado--\ndni\ncuit\n")
            with open(ruta_csv, "w", encoding="utf-8", newline="") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(["id", "texto_limpio"])
                w.writerow(["101", doc1])
                w.writerow(["102", doc2])

            resumen = procesar_csv(
                ruta_csv=ruta_csv,
                columna_texto="texto_limpio",
                ruta_palabras=ruta_kw,
                chars_antes=15,
                chars_despues=20,
                ruta_salida="out.csv",
                dir_output=tmpdir,
                habilitar_reduccion=False,
                solo_primer_fragmento=True,
            )

            self.assertIsNotNone(resumen["ruta_extra"])
            with open(resumen["ruta_salida"], encoding="utf-8-sig", newline="") as f:
                rows_main = list(csv.reader(f, delimiter=";"))
            self.assertEqual(rows_main[0], COLUMNAS_PRINCIPAL)
            idx_cant = COLUMNAS_PRINCIPAL.index("cantidad_palabras_clave")
            self.assertEqual(idx_cant, COLUMNAS_PRINCIPAL.index("palabra_clave") + 1)
            self.assertEqual(rows_main[1][idx_cant], "2")
            self.assertEqual(rows_main[2][idx_cant], "0")

            with open(resumen["ruta_extra"], encoding="utf-8-sig", newline="") as f:
                rows_extra = list(csv.reader(f, delimiter=";"))
            self.assertEqual(rows_extra[0], COLUMNAS_EXTRA)
            idx_cant_ext = COLUMNAS_EXTRA.index("cantidad_palabras_clave")
            idx_red_ext = COLUMNAS_EXTRA.index("palabra_reduccion")
            self.assertEqual(rows_extra[1][idx_cant_ext], "1")
            self.assertEqual(rows_extra[1][idx_red_ext], "fragmento_adicional")
            self.assertEqual(rows_extra[2][idx_cant_ext], "0")


if __name__ == "__main__":
    unittest.main()
