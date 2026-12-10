import argparse,csv,json,time,traceback
from pathlib import Path
from datetime import datetime
from typing import Any
from .comparador import clave,indice,comparar

ROOT=Path(__file__).resolve().parent

def leer(p): return json.loads(p.read_text(encoding='utf-8-sig'))
def guardar(p,x): p.write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf-8')

def main(modo):
    parser=argparse.ArgumentParser()
    parser.add_argument('--tipo',choices=['embargos','oficios'],default='embargos')
    parser.add_argument('--baseline',type=Path)
    parser.add_argument('--limite',type=int)
    parser.add_argument('--solo-consolidacion',action='store_true')
    args=parser.parse_args(); tipo=args.tipo
    if args.limite is not None and args.limite < 1: parser.error('--limite debe ser positivo')
    if args.solo_consolidacion: modo='consolidacion'
    base=args.baseline or ROOT/'baseline'/tipo
    h=leer(base/'predicciones_por_documento.json'); c=leer(base/'consolidacion.json')
    H,C=indice(h),indice(c)
    # Validar que ambos archivos contengan los mismos documentos.
    if H.keys() != C.keys():
        raise ValueError(
            "Baseline inconsistente: documentos distintos"
        )

    # Comparar los textos cuando la consolidación histórica los incluya.
    for k, documento in H.items():
        if "texto_completo" in C[k]:
            if documento["texto_completo"] != C[k]["texto_completo"]:
                raise ValueError(
                    f"Baseline inconsistente: texto distinto en documento {k}"
                )
    from production.src.pipeline import PipelineIdentificacionRoles
    from production.src.gliner_pipeline import GlinerPipeline
    from production.src.fragment_adapter import adaptar_fragmentos
    pipe=PipelineIdentificacionRoles(tipo); gliner=None
    out=ROOT.parent/'outputs'/'regresion'/tipo/modo/datetime.now().strftime('%Y%m%d-%H%M%S-%f'); out.mkdir(parents=True)
    filas=[]; detalles=[]; pred=[]; cons=[]; extr=[]; inicio=time.perf_counter()
    seleccion=list(H.items())[:args.limite]
    for k,d in seleccion:
        t = time.perf_counter()
        fila: dict[str, Any] = {'id': k[0], 'numero_archivo': k[1]}
        try:
            if modo=='consolidacion':
                g=d; n=pipe.consolidar(g)
            elif modo=='pipeline':
                res=pipe.procesar({'id':k[0],'nombre_archivo':d['nombre'],'texto_ocr':d['texto_completo']},numero_archivo=k[1]); g=res['gliner']; n=res['consolidacion']; extr.append(res['extraccion_fragmentos'])
            else:
                rs=[r for r in d['resultados'] if r.get('fragmento')]
                e={'id':k[0],'nombre_archivo':d['nombre'],'texto_completo':d['texto_completo'],'contexto_embargado':rs[0].get('contexto_embargado','') if rs else '', 'palabras_clave_contexto':rs[0].get('palabra_clave_contexto','') if rs else '', 'fragmentos_principales':rs}
                registros=adaptar_fragmentos(e,k[1])
                for registro,r in zip(registros,rs):
                    registro.contador_interno=str(r['contador_interno']); registro.metadata['contador_interno']=registro.contador_interno
                if registros:
                    if gliner is None: gliner=GlinerPipeline(tipo)
                    gs=gliner.procesar(registros)
                    if len(gs)!=1: raise RuntimeError('Se esperaba un documento')
                    g=gs[0]
                else: g={**d,'resultados':[]}
                n=pipe.consolidar(g)
            pred.append(g); cons.append(n)
            fila.update(comparar(d,g,C[k],n,tipo)); fila['error']=''
        except Exception:
            fila.update(coincide=False,error=traceback.format_exc())
        fila['segundos']=round(time.perf_counter()-t,3); filas.append(fila)
        guardar(out/'avance.json',filas)
        print(
            f"{k[1]} | "
            f"fragmento={fila.get('texto_fragmento_igual', False)} | "
            f"personas={fila.get('personas_iguales', False)} | "
            f"decision={fila.get('decisiones_iguales', False)} | "
            f"funcional={fila.get('coincidencia_funcional', False)} | "
            f"{fila['segundos']} s",
            flush=True,
        )
    resumen: dict[str, Any] = {'tipo':tipo,'modo':modo,'total':len(seleccion),'coinciden':sum(f['coincide'] for f in filas),'errores':sum(bool(f['error']) for f in filas),'suficientes':sum(bool(x['suficiente']) for x in cons),'insuficientes':sum(not x['suficiente'] for x in cons),'segundos':round(time.perf_counter()-inicio,3)}
    metricas = (
        "texto_fragmento_igual",
        "metadatos_fragmento_iguales",
        "contexto_embargado_igual",
        "fragmentos_iguales",
        "candidatos_iguales",
        "predicciones_exactas",
        "personas_iguales",
        "decisiones_iguales",
        "coincidencia_funcional",
        "coincidencia_exacta",
    )
    for key in metricas:
        resumen[key] = sum(f.get(key, False) for f in filas)
    for name,value in [('resumen',resumen),('predicciones_por_documento',pred),('consolidacion',cons),('fragmentos',extr),('diferencias',[f for f in filas if not f.get('coincidencia_exacta', False)]),('suficientes',[x for x in cons if x['suficiente']]),('insuficientes',[x for x in cons if not x['suficiente']])]: guardar(out/f'{name}.json',value)
    campos=list(dict.fromkeys(k for f in filas for k in f))
    with (out/'comparacion.csv').open('w',encoding='utf-8-sig',newline='') as fp:
        w=csv.DictWriter(fp,fieldnames=campos); w.writeheader(); w.writerows({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else v for k,v in f.items()} for f in filas)
    print(json.dumps(resumen,ensure_ascii=False,indent=2)); print(out)
    return int(bool(resumen['errores'] or resumen['coinciden']!=len(seleccion)))
