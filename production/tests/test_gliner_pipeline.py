"""Pruebas del pipeline en memoria, sin cargar pesos de GLiNER."""
from copy import deepcopy
import json
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from production.src import gliner_pipeline as gp
from production.src import document_builder as exporter
from production.src import thresholds as run_experiment
from production.src.data_loader import InputRecord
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
    # Sustituir también el constructor externo de validadores, no el builder.
    validator = Mock()
    monkeypatch.setitem(sys.modules, 'gliner2', SimpleNamespace(RegexValidator=validator))
    carga = Mock(return_value=LoadedModel(modelo, 'gliner2', 'fastino/gliner2-multi-v1', 'GLiNER2 Multi v1'))
    monkeypatch.setattr(gp, 'load_model', carga)
    pipeline = gp.GlinerPipeline(tipo)
    return SimpleNamespace(tipo=tipo, sufijo=sufijo, estructura=estructura,
                           modelo=modelo, schema=schema, carga=carga, pipeline=pipeline,
                           validator=validator)


def registro(id='doc-1', contador='1', numero='1', nombre='JUAN PEREZ', dni='30123456'):
    texto = f'{nombre}, DNI {dni}.'
    return InputRecord(numero_archivo=numero, id=id, nombre='ejemplo', texto=texto,
        modo_entrada='fragmentos', contador_interno=contador, palabra_clave='dni',
        categoria='Datos_Embargado', posicion_inicio=str(texto.index('DNI')),
        posicion_fin=str(texto.index('DNI')+3), inicio_fragmento='0', fin_fragmento=str(len(texto)),
        metadata={'texto_completo':'Documento completo', 'contexto_embargado':'Contexto de prueba',
                  'palabra_clave_contexto':'contexto'})


def candidato(e, nombre='JUAN PEREZ', dni='30123456'):
    return {f'nombre_{e.sufijo}': {'text':nombre,'confidence':.97,'start':0,'end':len(nombre)},
            f'dni_{e.sufijo}': {'text':dni,'confidence':.98,'start':len(nombre)+6,'end':len(nombre)+14},
            f'cuit_cuil_{e.sufijo}': None, f'rol_{e.sufijo}': None}


def test_configuracion(entorno):
    e=entorno; p=e.pipeline
    assert p.tipo_documento == e.tipo
    assert p.experiment['text_column']=='fragmento'
    assert p.experiment['input_mode']=='fragmentos'
    assert p.experiment['threshold']==.5
    assert p.model_config['model_id']=='fastino/gliner2-multi-v1'
    assert p.model_config['device']=='cpu'
    assert p.schema.schema_type=='structured'
    assert p.schema.schema_id == ('schema_v7_persona_embargada_fragmentos' if e.tipo=='embargos' else 'schema_v1_persona_objeto_oficio_fragmentos')
    e.carga.assert_called_once_with(p.model_config)
    e.schema.structure.assert_called_once_with(e.estructura)


def test_thresholds_y_validadores(entorno):
    e=entorno; p=e.pipeline
    id_thr=.5 if e.tipo=='embargos' else .3
    esperado={f'nombre_{e.sufijo}':.5,f'dni_{e.sufijo}':id_thr,f'cuit_cuil_{e.sufijo}':id_thr,f'rol_{e.sufijo}':.5}
    assert p.schema.thresholds==esperado
    campos={c.args[0]:c.kwargs for c in e.schema.field.call_args_list}
    assert set(campos)==set(esperado)
    for campo, umbral in esperado.items():
        assert campos[campo]['threshold']==umbral
    assert campos[f'dni_{e.sufijo}']['validators']
    assert campos[f'cuit_cuil_{e.sufijo}']['validators']
    assert campos[f'rol_{e.sufijo}']['choices']
    assert e.validator.call_count==2
    original=gp.load_schemas_config()['schemas'][p.schema.schema_id]
    assert all(f['threshold'] is None for f in original['fields'].values())


def test_entrada_vacia(entorno, monkeypatch):
    for nombre in ('run_inference','postprocess_results','build_document_rows'):
        monkeypatch.setattr(gp,nombre,Mock(side_effect=AssertionError(nombre)))
    assert entorno.pipeline.procesar([])==[]
    entorno.modelo.extract.assert_not_called()


def test_candidato_y_metadatos(entorno):
    e=entorno; r=registro(); original=deepcopy(r)
    e.modelo.extract.return_value={e.estructura:[candidato(e)]}
    docs=e.pipeline.procesar([r])
    e.modelo.extract.assert_called_once_with(r.texto,e.schema,include_confidence=True,include_spans=True,threshold=.5)
    assert len(docs)==1
    d=docs[0]; assert d['id']==r.id and d['numero_archivo']==r.numero_archivo
    assert d['nombre']==r.nombre and d['texto_completo']==r.metadata['texto_completo']
    assert len(d['resultados'])==1
    f=d['resultados'][0]
    assert f['status']=='candidato_unico'
    assert f['tipo_entrada_modelo']=='fragmento'
    assert f['fragmento']==f['texto_entrada_modelo']==r.texto
    for k in ('contador_interno','palabra_clave','categoria','posicion_inicio','posicion_fin','inicio_fragmento','fin_fragmento'):
        assert f[k]==getattr(r,k)
    for k in ('contexto_embargado','palabra_clave_contexto'):
        assert f[k]==r.metadata[k]
    c=f['candidates'][0]
    assert c['tipo']==e.estructura
    assert c[f'nombre_{e.sufijo}']=='JUAN PEREZ'
    assert c[f'dni_{e.sufijo}']=='30123456'
    assert c[f'nombre_{e.sufijo}_confidence']==.97
    assert c[f'dni_{e.sufijo}_confidence']==.98
    assert c[f'nombre_{e.sufijo}_span_inicio']==0
    assert c[f'nombre_{e.sufijo}_span_fin']==10
    assert c[f'rol_{e.sufijo}'] is None
    assert r==original
    assert json.loads(json.dumps(docs))==docs


@pytest.mark.parametrize('respuesta',['vacia','nula','campos_nulos'])
def test_sin_candidatos(entorno,respuesta):
    e=entorno
    e.modelo.extract.return_value={'vacia':{e.estructura:[]},'nula':None,'campos_nulos':{e.estructura:[{f'nombre_{e.sufijo}':None}]}}[respuesta]
    f=e.pipeline.procesar([registro()])[0]['resultados'][0]
    assert f['status']=='no_detectado' and f['candidates']==[]


def test_multiples_candidatos(entorno):
    e=entorno
    e.modelo.extract.return_value={e.estructura:[candidato(e),candidato(e,'MARIA GOMEZ','32123456')]}
    f=e.pipeline.procesar([registro(nombre='JUAN PEREZ, DNI 30123456; MARIA GOMEZ',dni='32123456')])[0]['resultados'][0]
    assert f['status']=='multiples_candidatos'
    assert [c[f'nombre_{e.sufijo}'] for c in f['candidates']]==['JUAN PEREZ','MARIA GOMEZ']


def test_agrupar_fragmentos(entorno):
    e=entorno
    e.modelo.extract.side_effect=[{e.estructura:[candidato(e)]},{e.estructura:[]}]
    docs=e.pipeline.procesar([registro(),registro(contador='2')])
    assert len(docs)==1
    assert [f['contador_interno'] for f in docs[0]['resultados']]==['1','2']
    assert [f['status'] for f in docs[0]['resultados']]==['candidato_unico','no_detectado']
    assert e.modelo.extract.call_count==2


def test_documentos_separados(entorno):
    e=entorno; e.modelo.extract.return_value={e.estructura:[]}
    docs=e.pipeline.procesar([registro(),registro(id='doc-2'),registro(numero='2')])
    assert [(d['numero_archivo'],d['id']) for d in docs]==[('1','doc-1'),('1','doc-2'),('2','doc-1')]
    assert all(len(d['resultados'])==1 for d in docs)


def test_reutilizacion(entorno):
    e=entorno
    e.modelo.extract.side_effect=[{e.estructura:[candidato(e)]},{e.estructura:[]}]
    primero=e.pipeline.procesar([registro()]); copia=deepcopy(primero)
    segundo=e.pipeline.procesar([registro(id='doc-2')])
    assert primero==copia and segundo[0]['id']=='doc-2'
    assert segundo[0]['resultados'][0]['candidates']==[]
    assert e.carga.call_count==1 and e.modelo.create_schema.call_count==1


def test_sin_exportaciones(entorno,monkeypatch,tmp_path):
    e=entorno; e.modelo.extract.return_value={e.estructura:[]}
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
    assert e.pipeline.procesar([registro()])
    assert list(tmp_path.iterdir())==[]


def test_error_inferencia(entorno):
    entorno.modelo.extract.side_effect=RuntimeError('error simulado')
    with pytest.raises(RuntimeError,match='error simulado'):
        entorno.pipeline.procesar([registro()])
