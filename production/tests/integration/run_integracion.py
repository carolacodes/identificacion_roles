"""Integracion real; ejecutar desde la raiz con python -m production.tests.integration.run_integracion."""
import argparse
import csv
import json
import re
import time
import traceback
import unicodedata
from pathlib import Path
from datetime import datetime

BASE = Path(__file__).resolve().parent

def nombre_normalizado(s):
    s = unicodedata.normalize('NFKD', str(s or ''))
    s = ''.join(c for c in s if not unicodedata.combining(c)).upper()
    return ' '.join(sorted(re.findall(r'[A-Z0-9]+', s)))

def identidad(p):
    return (nombre_normalizado(p.get('nombre')), re.sub(r'\D', '', str(p.get('dni') or '')), re.sub(r'\D', '', str(p.get('cuit') or '')))

def evaluar(esperado, obtenido):
    # Comparacion uno a uno: nombre y todos los identificadores esperados.
    pendientes = list(obtenido)
    faltantes = []
    for p in esperado:
        n,d,c = identidad(p)
        idx = next((i for i,q in enumerate(pendientes) if (lambda x: x[0]==n and (not d or x[1]==d) and (not c or x[2]==c) and bool(d or c))(identidad(q))), None)
        if idx is None: faltantes.append(p)
        else: pendientes.pop(idx)
    return faltantes, pendientes

def ejecutar(tipo, casos, procesar):
    sufijo = 'embargado' if tipo == 'embargos' else 'persona'
    clave = 'personas_embargadas' if tipo == 'embargos' else 'personas_objeto_oficio'
    filas, detalles = [], []
    for i, caso in enumerate(casos, 1):
        doc, esperado = caso['documento'], caso['esperado']
        inicio = time.perf_counter()
        fila = {'id':doc['id'], 'caso':caso['caso'], 'suficiente_esperado':esperado['suficiente']}
        detalle = {'caso':caso, 'resultado':None}
        try:
            r = procesar(doc, numero_archivo=str(i))
            detalle['resultado'] = r
            c = r['consolidacion']
            personas = [{'nombre':p.get('nombre_'+sufijo), 'dni':p.get('dni_'+sufijo), 'cuit':p.get('cuit_cuil_'+sufijo)} for p in c[clave]]
            # Casos ambiguos: no se fija una identidad aceptable; se exige insuficiencia.
            objetivos = esperado['personas']
            faltantes, extras = evaluar(objetivos, personas) if objetivos is not None else (None,None)
            coincide = c['suficiente'] == esperado['suficiente'] and (objetivos is None or not (faltantes or extras))
            fila.update(estado=c['estado'], suficiente=c['suficiente'], fragmentos=len(r['extraccion_fragmentos']['fragmentos_principales']), personas=len(personas), faltantes=None if faltantes is None else len(faltantes), extras=None if extras is None else len(extras), coincide=coincide, motivos=json.dumps(c.get('motivos_insuficiencia',[]),ensure_ascii=False), error='')
            detalle.update(personas_obtenidas=personas, faltantes=faltantes, extras=extras, coincide=coincide)
        except Exception as exc:
            fila.update(coincide=False,error=str(exc))
            detalle['error']=traceback.format_exc()
        fila['segundos']=round(time.perf_counter()-inicio,3)
        filas.append(fila); detalles.append(detalle)
        print(f"{doc['id']} | {fila.get('estado','ERROR')} | coincide={fila['coincide']} | {fila['segundos']} s", flush=True)
    return filas, detalles

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tipo',required=True,choices=['embargos','oficios'])
    args=parser.parse_args()
    if args.tipo=='embargos':
        from production.src.run_embargos import procesar_embargo as procesar
    else:
        from production.src.run_oficios import procesar_oficio as procesar
    casos=json.loads((BASE/'casos'/f'{args.tipo}.json').read_text(encoding='utf-8'))
    salida=BASE.parent/'outputs'/'integracion'/args.tipo/datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    salida.mkdir(parents=True,exist_ok=False)
    filas, detalles=ejecutar(args.tipo,casos,procesar)
    resumen={'tipo':args.tipo,'total':len(filas),'coinciden':sum(f['coincide'] for f in filas),'errores':sum(bool(f.get('error')) for f in filas),'suficientes':sum(f.get('suficiente') is True for f in filas),'insuficientes':sum(f.get('suficiente') is False for f in filas),'segundos':round(sum(f['segundos'] for f in filas),3)}
    for nombre,datos in [('resultados',detalles),('resumen',resumen)]:
        (salida/f'{nombre}.json').write_text(json.dumps(datos,ensure_ascii=False,indent=2),encoding='utf-8')
    campos=list(dict.fromkeys(k for f in filas for k in f))
    with (salida/'resultados.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=campos); w.writeheader(); w.writerows(filas)
    print(json.dumps(resumen,ensure_ascii=False,indent=2)); print(f'Salida: {salida}')
    return 1 if resumen['errores'] else 0

if __name__=='__main__':
    raise SystemExit(main())
