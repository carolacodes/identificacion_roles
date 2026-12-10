"""Pruebas integrales en memoria con predicciones GLiNER simuladas."""
from copy import deepcopy
import json
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from production.src import pipeline as pp
from production.src import gliner_pipeline as gp
from production.src import document_builder as exporter
from production.src import thresholds as run_experiment
from production.src.model_loader import LoadedModel


@pytest.fixture(params=['embargos', 'oficios'])
def entorno(request, monkeypatch):
    tipo = request.param
    sufijo = 'embargado' if tipo == 'embargos' else 'persona'
    estructura = 'persona_embargada' if tipo == 'embargos' else 'persona_objeto_oficio'
    modelo = Mock()
    schema = Mock()
    schema.structure.return_value = schema
    schema.field.return_value = schema
    modelo.create_schema.return_value = schema
    monkeypatch.setitem(sys.modules, 'gliner2', SimpleNamespace(RegexValidator=Mock()))
    carga = Mock(return_value=LoadedModel(modelo, 'gliner2', 'fastino/gliner2-multi-v1', 'GLiNER2 Multi v1'))
    monkeypatch.setattr(gp, 'load_model', carga)
    return SimpleNamespace(tipo=tipo, sufijo=sufijo, estructura=estructura, modelo=modelo,
        carga=carga, pipeline=pp.PipelineIdentificacionRoles(tipo),
        cantidad='cantidad_embargados' if tipo=='embargos' else 'cantidad_personas_objeto_oficio')


def documento(e, contenido='JUAN CARLOS PEREZ, DNI 30123456.', id='doc-1'):
    prefijo = ('Se ordena trabar embargo sobre los fondos de ' if e.tipo=='embargos'
               else 'Se solicita informar los datos de ')
    return {'id':id, 'nombre_archivo':id, 'clasificacion':e.tipo, 'texto_ocr':prefijo+contenido}


def respuesta(e, *personas):
    def extraer(texto, *args, **kwargs):
        candidatos=[]
        for nombre,dni in personas:
            if nombre not in texto or dni not in texto:
                continue
            n=texto.index(nombre); d=texto.index(dni)
            candidatos.append({f'nombre_{e.sufijo}':{'text':nombre,'confidence':.97,'start':n,'end':n+len(nombre)},
                f'dni_{e.sufijo}':{'text':dni,'confidence':.98,'start':d,'end':d+len(dni)},
                f'cuit_cuil_{e.sufijo}':None, f'rol_{e.sufijo}':None})
        return {e.estructura:candidatos}
    e.modelo.extract.side_effect=extraer


def test_tipo_invalido():
    with pytest.raises(ValueError, match='Tipo de documento no soportado'):
        pp.PipelineIdentificacionRoles('desconocido')


def test_documento_valido(entorno):
    e=entorno; respuesta(e, ('JUAN CARLOS PEREZ','30123456'))
    d=documento(e); original=deepcopy(d)
    r=e.pipeline.procesar(d, numero_archivo='7')
    assert set(r)=={'tipo_documento','extraccion_fragmentos','gliner','consolidacion'}
    assert r['tipo_documento']==e.tipo and d==original
    x=r['extraccion_fragmentos']; g=r['gliner']; c=r['consolidacion']
    assert x['tiene_coincidencias'] and x['clasificacion']==e.tipo
    assert g['id']==d['id'] and g['numero_archivo']=='7' and g['nombre']==d['nombre_archivo']
    assert g['texto_completo']==x['texto_completo']==d['texto_ocr']
    f=g['resultados'][0]; original_f=x['fragmentos_principales'][0]
    assert f['fragmento']==f['texto_entrada_modelo']==original_f['fragmento']
    for k in ('posicion_inicio','posicion_fin','inicio_fragmento','fin_fragmento'):
        assert f[k]==str(original_f[k])
    assert f['status']=='candidato_unico'
    assert f['candidates'][0][f'dni_{e.sufijo}']=='30123456'
    assert c['estado']=='RESUELTO' and c['suficiente'] is True and c[e.cantidad]==1
    assert json.loads(json.dumps(r))==r
    e.carga.assert_called_once()


@pytest.mark.parametrize('texto',['','Se comunica la recepción.','Se informa DNI sin número asignado.'])
def test_sin_fragmentos(entorno,texto):
    e=entorno; d={'id':'sin-frag','nombre_archivo':'ejemplo','texto_ocr':texto}
    r=e.pipeline.procesar(d,numero_archivo='9')
    assert not r['extraccion_fragmentos']['fragmentos_principales']
    assert r['gliner']=={'id':'sin-frag','numero_archivo':'9','nombre':'ejemplo','texto_completo':texto,'resultados':[]}
    c=r['consolidacion']
    assert c['estado']=='NO_RESUELTO' and c['suficiente'] is False and c[e.cantidad]==0
    assert c['requiere_revision'] is False
    assert e.pipeline.gliner is None
    e.carga.assert_not_called(); e.modelo.extract.assert_not_called()


def test_fragmento_sin_candidatos(entorno):
    e=entorno; respuesta(e)
    r=e.pipeline.procesar(documento(e))
    assert r['extraccion_fragmentos']['tiene_coincidencias']
    assert r['gliner']['resultados'][0]['status']=='no_detectado'
    assert r['gliner']['resultados'][0]['candidates']==[]
    assert r['consolidacion']['estado']=='NO_RESUELTO'
    assert r['consolidacion']['suficiente'] is False
    e.carga.assert_called_once(); e.modelo.extract.assert_called_once()


def test_tercero_fuerte(entorno):
    e=entorno; respuesta(e,('JUAN CARLOS PEREZ','30123456'))
    r=e.pipeline.procesar({'id':'tercero','texto_ocr':'Firmado digitalmente por JUAN CARLOS PEREZ, DNI 30123456.'})
    # La reducción puede eliminar la firma antes de llegar a GLiNER.
    assert r['consolidacion']['estado']=='NO_RESUELTO'
    assert r['consolidacion'][e.cantidad]==0
    if r['extraccion_fragmentos']['fragmentos_principales']:
        assert r['gliner']['resultados'][0]['candidates']
    else:
        assert r['extraccion_fragmentos']['fragmentos_reducidos']
        e.carga.assert_not_called()


def test_reutilizacion_e_independencia(entorno):
    e=entorno; respuesta(e,('JUAN CARLOS PEREZ','30123456'),('MARIA ELENA GOMEZ','32123456'))
    assert e.pipeline.gliner is None
    a=e.pipeline.procesar(documento(e)); copia=deepcopy(a); instancia=e.pipeline.gliner
    b=e.pipeline.procesar(documento(e,'MARIA ELENA GOMEZ, DNI 32123456.','doc-2'))
    vacio=e.pipeline.procesar({'id':'doc-3','texto_ocr':''})
    assert a==copia and b['gliner']['id']=='doc-2'
    assert b['gliner']['resultados'][0]['candidates'][0][f'nombre_{e.sufijo}']=='MARIA ELENA GOMEZ'
    assert b['consolidacion']['estado']=='RESUELTO'
    assert vacio['gliner']['resultados']==[] and vacio['consolidacion']['estado']=='NO_RESUELTO'
    assert e.pipeline.gliner is instancia
    e.carga.assert_called_once(); assert e.modelo.extract.call_count==2


def test_campo_texto_personalizado(entorno):
    e=entorno; respuesta(e,('JUAN CARLOS PEREZ','30123456'))
    d=documento(e); d['contenido']=d['texto_ocr']; d['texto_ocr']='Ignorar'
    r=e.pipeline.procesar(d,campo_texto='contenido')
    assert r['gliner']['texto_completo']==d['contenido']
    assert r['consolidacion']['estado']=='RESUELTO'


def test_sin_exportaciones(entorno,monkeypatch,tmp_path):
    e=entorno; respuesta(e,('JUAN CARLOS PEREZ','30123456'))
    monkeypatch.chdir(tmp_path)
    for modulo, nombres in [
        (exporter, (
            "_write_json",
            "_write_csv",
            "_write_yaml",
            "export_results",
            "export_consolidation",
        )),
        (run_experiment, (
            "export_results",
            "setup_logging",
        )),
    ]:
        for nombre in nombres:
            assert not hasattr(modulo, nombre)
    assert e.pipeline.procesar(documento(e))['consolidacion']['suficiente']
    assert list(tmp_path.iterdir())==[]


def test_error_inferencia(entorno):
    entorno.modelo.extract.side_effect=RuntimeError('error simulado')
    with pytest.raises(RuntimeError,match='error simulado'):
        entorno.pipeline.procesar(documento(entorno))


@pytest.mark.parametrize('cantidad',[0,2])
def test_cardinalidad_invalida(entorno,monkeypatch,cantidad):
    # Inyectar una salida inválida en la frontera de agrupación.
    monkeypatch.setattr(gp,'build_document_rows',Mock(return_value=[{} for _ in range(cantidad)]))
    respuesta(entorno)
    with pytest.raises(RuntimeError,match='exactamente un documento'):
        entorno.pipeline.procesar(documento(entorno))


def test_multiples_fragmentos(entorno):
    e=entorno; respuesta(e,('JUAN CARLOS PEREZ','30123456'),('MARIA ELENA GOMEZ','32123456'))
    d=documento(e,'JUAN CARLOS PEREZ, DNI 30123456. '+('Informacion complementaria del expediente '*20)+
        ' Se solicita informar los datos de MARIA ELENA GOMEZ, DNI 32123456.')
    r=e.pipeline.procesar(d)
    cantidad=1 if e.tipo=='embargos' else 2
    assert len(r['extraccion_fragmentos']['fragmentos_principales'])==cantidad
    assert len(r['gliner']['resultados'])==cantidad
    assert r['consolidacion'][e.cantidad]==cantidad
    assert r['consolidacion']['estado']==('RESUELTO' if cantidad==1 else 'RESUELTO_MULTIPLE')
