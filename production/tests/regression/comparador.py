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

def textos_fragmentos(d):
    return [
        str(r["fragmento"])
        for r in d["resultados"]
        if r.get("fragmento")
    ]


def metadatos_fragmentos(d):
    campos = (
        "palabra_clave",
        "categoria",
        "contador_interno",
        "posicion_inicio",
        "posicion_fin",
        "inicio_fragmento",
        "fin_fragmento",
    )

    return [
        {k: str(r.get(k) or "") for k in campos}
        for r in d["resultados"]
        if r.get("fragmento")
    ]


def contextos_fragmentos(d):
    campos = (
        "contexto_embargado",
        "palabra_clave_contexto",
    )

    return [
        {k: str(r.get(k) or "") for k in campos}
        for r in d["resultados"]
        if r.get("fragmento")
    ]


def comparar(h, g, c, n, tipo):
    # Comparación de fragmentos
    texto_igual = textos_fragmentos(h) == textos_fragmentos(g)
    metadatos_iguales = (
        metadatos_fragmentos(h) == metadatos_fragmentos(g)
    )
    contexto_igual = (
        contextos_fragmentos(h) == contextos_fragmentos(g)
    )

    fragmentos_iguales = fragmentos(h) == fragmentos(g)

    # Comparación de GLiNER
    ca = candidatos(h) == candidatos(g)
    exacto = h["resultados"] == g["resultados"]

    # Comparación de personas consolidadas
    ph = personas(c, tipo)
    pn = personas(n, tipo)
    personas_iguales = ph == pn

    # Comparación de decisiones
    campos = (
        "estado",
        "suficiente",
        "requiere_revision",
        "motivos_insuficiencia",
        "cantidad_conflictos_identificador",
    )

    if tipo == "oficios":
        campos = (
            "estado",
            "suficiente",
            "conflictos_identidad",
        )

    decisiones = {
        k: {
            "historico": c.get(k),
            "nuevo": n.get(k),
        }
        for k in campos
        if c.get(k) != n.get(k)
    }

    decisiones_iguales = not decisiones

    # Coincidencia funcional
    coincidencia_funcional = (
        ca
        and personas_iguales
        and decisiones_iguales
    )

    # Coincidencia estricta de las dimensiones comparadas
    coincidencia_exacta = (
        fragmentos_iguales
        and exacto
        and coincidencia_funcional
    )

    return dict(
        texto_fragmento_igual=texto_igual,
        metadatos_fragmento_iguales=metadatos_iguales,
        contexto_embargado_igual=contexto_igual,
        fragmentos_iguales=fragmentos_iguales,
        candidatos_iguales=ca,
        predicciones_exactas=exacto,
        personas_iguales=personas_iguales,
        decisiones_iguales=decisiones_iguales,
        coincidencia_funcional=coincidencia_funcional,
        coincidencia_exacta=coincidencia_exacta,
        coincide=coincidencia_funcional,
        personas_historicas=sum(ph.values()),
        personas_nuevas=sum(pn.values()),
        faltantes_vs_historico=[
            json.loads(x)
            for x in (ph - pn).elements()
        ],
        adicionales_vs_historico=[
            json.loads(x)
            for x in (pn - ph).elements()
        ],
        diferencias_decision=decisiones,
        estado_historico=c.get("estado"),
        estado_nuevo=n.get("estado"),
        suficiente_historico=c.get("suficiente"),
        suficiente_nuevo=n.get("suficiente"),
    )
