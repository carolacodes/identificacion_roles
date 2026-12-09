"""Comparación histórica; no equivale a evaluación contra gold."""
import json
from collections import Counter

def clave(d):
    return str(d['id']), str(d['numero_archivo'])

def indice(ds):
    out = {clave(d): d for d in ds}
    if len(out) != len(ds): raise ValueError('Documentos duplicados en baseline')
    return out

def canon(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True)

def bolsa(xs):
    return Counter(canon(x) for x in xs)

def fragmentos(d):
    campos = ('fragmento','contexto_embargado','palabra_clave_contexto','palabra_clave','categoria','contador_interno','posicion_inicio','posicion_fin','inicio_fragmento','fin_fragmento')
    return [{k: str(r.get(k) or '') for k in campos} for r in d['resultados'] if r.get('fragmento')]

def sin_confianza(x):
    if isinstance(x, dict): return {k:sin_confianza(v) for k,v in x.items() if 'confidence' not in k and k != 'score'}
    if isinstance(x,list): return [sin_confianza(v) for v in x]
    return x

def candidatos(d):
    return bolsa({'fragmento':r.get('fragmento'),'candidato':sin_confianza(c)} for r in d['resultados'] for c in r.get('candidates',[]))

def personas(d,tipo):
    campos = ('nombre_embargado','dni_embargado','cuit_cuil_embargado') if tipo=='embargos' else ('nombre_persona','dni_persona','cuit_cuil_persona')
    lista = 'personas_embargadas' if tipo=='embargos' else 'personas_objeto_oficio'
    return bolsa({k:p.get(k) or '' for k in campos} for p in d.get(lista,[]))

def comparar(h,g,c,n,tipo):
    f=fragmentos(h)==fragmentos(g)
    ca=candidatos(h)==candidatos(g)
    exacto=h['resultados']==g['resultados']
    ph,pn=personas(c,tipo),personas(n,tipo)
    campos=('estado','suficiente','requiere_revision','motivos_insuficiencia','cantidad_conflictos_identificador')
    if tipo == 'oficios':
        # Comparar decisiones equivalentes, no campos añadidos al formato.
        campos = ('estado', 'suficiente', 'conflictos_identidad')
    decisiones={k:{'historico':c.get(k),'nuevo':n.get(k)} for k in campos if c.get(k)!=n.get(k)}
    return dict(fragmentos_iguales=f,candidatos_iguales=ca,predicciones_exactas=exacto,personas_iguales=ph==pn,decisiones_iguales=not decisiones,coincide=f and ca and ph==pn and not decisiones,personas_historicas=sum(ph.values()),personas_nuevas=sum(pn.values()),faltantes_vs_historico=[json.loads(x) for x in (ph-pn).elements()],adicionales_vs_historico=[json.loads(x) for x in (pn-ph).elements()],diferencias_decision=decisiones,estado_historico=c.get('estado'),estado_nuevo=n.get('estado'),suficiente_historico=c.get('suficiente'),suficiente_nuevo=n.get('suficiente'))
