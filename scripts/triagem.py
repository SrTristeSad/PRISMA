"""Integra as redes V13 à fila de coleta, sem aprovar nem alterar o acervo."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from urllib.parse import urlsplit

from acervo import ROOT, canonical_url, source_id, validate

sys.path.insert(0,str(ROOT/"neural"))
import prisma_neural
from dados_treino import training_data

QUEUE=ROOT/"data/coleta_pendente.json"
CATALOG=ROOT/"data/acervo.json"
MAX_INPUT=500
SUGGESTIONS=3


def build_model():
    articles=training_data(ROOT/"neural/amostra_treino_ampliado.json")
    pairs=[{"a":a["id"],"b":b["id"],"relacionadas":a["evento"]==b["evento"]}
           for a,b in combinations(articles,2)]
    model=prisma_neural.train(articles,pairs)
    if model["version"]!=13 or model["explorer"].hidden_layer_sizes!=(50,) or model["verifier"].hidden_layer_sizes!=(50,):
        raise ValueError("Núcleo V13 de duas camadas ocultas de 50 neurônios esperado")
    return model,len(articles)


def excluded(url):
    path=urlsplit(url).path
    return "/especial-publicitario/" in path or "/playlist/" in path


def prepare(db,queue):
    validate(db)
    source_by_id={s["id"]:s for s in db["fontes"]}
    event_by_id={e["id"]:e for e in db["eventos"]}
    records_by_source=defaultdict(list)
    texts=[]
    mapping={}
    for r in db["registros"]:
        records_by_source[r["fonte_id"]].append(r)
        key="ref:"+r["id"]
        texts.append({"id":key,"texto":r["resumo"]})
        mapping[key]={"tipo":"acervo","fonte_id":r["fonte_id"],"evento_id":r["evento_id"],
                      "rotulo":event_by_id[r["evento_id"]]["rotulo"],
                      "url":source_by_id[r["fonte_id"]]["url"]}
    result={}
    for c in queue:
        sid=c["id"]
        url=canonical_url(c["url"])
        if sid in result or c["url"]!=url or source_id(url)!=sid:
            raise ValueError("ID/URL inválido ou repetido na fila")
        row={"fonte_id":sid,"url":url,"titulo":c.get("titulo"),
             "data_publicacao":c.get("data_publicacao"),
             "data_indicada_url":c.get("data_indicada_url"),
             "setor_sugerido":c.get("setor_sugerido"),"sugestoes":[]}
        result[sid]=row
        if c["situacao"]!="revisao-pendente":
            row["situacao"]="ja-revisada"
        elif sid in source_by_id:
            row["situacao"]="url-ja-cadastrada"
            row["eventos_existentes"]=sorted({r["evento_id"] for r in records_by_source[sid]})
        elif excluded(url):
            row["situacao"]="formato-fora-da-triagem"
        elif not isinstance(c.get("titulo"),str) or len(prisma_neural.raw_tokens(c["titulo"]))<3:
            row["situacao"]="metadados-insuficientes"
        else:
            row["situacao"]="aguardando-redes"
            key="fila:"+sid
            texts.append({"id":key,"texto":c["titulo"]})
            mapping[key]={"tipo":"fila","fonte_id":sid,"evento_id":None,"rotulo":c["titulo"],"url":url}
    return texts,mapping,result


def analyze(db,queue,model,training_size,top_k=SUGGESTIONS,scorer=prisma_neural.suggest):
    texts,mapping,result=prepare(db,queue)
    # Limite explícito: o núcleo atual materializa matrizes de similaridade NxN.
    if len(texts)>MAX_INPUT:
        raise ValueError(f"Triagem V13 limitada a {MAX_INPUT} textos; particione o acervo antes de executar")
    active={sid for sid,r in result.items() if r["situacao"]=="aguardando-redes"}
    ranked=defaultdict(list)
    if active and len(texts)>1:
        for candidate in scorer(model,texts,top_k=min(18,len(texts)-1)):
            origin=mapping[candidate["origem"]]
            if origin["tipo"]!="fila":
                continue
            sid=origin["fonte_id"]
            target_id=candidate.get("candidata")
            if not target_id or candidate.get("pontuacao_verificadora") is None:
                continue
            target=mapping[target_id]
            if target["fonte_id"]==sid:
                continue
            ranked[sid].append(dict(target,semelhanca_exploradora=candidate["semelhanca_exploradora"],
                                     pontuacao_busca=candidate["pontuacao_busca"],
                                     pontuacao_verificadora=candidate["pontuacao_verificadora"],
                                     prioridade=candidate["prioridade_verificadora"],aviso=candidate.get("aviso")))
    for sid in active:
        row=result[sid]
        # Seleção inicial pela exploradora; revisão ordenada pela verificadora.
        # Deduplicar acontecimentos já registrados, não eliminar publicações.
        seen=set()
        for c in sorted(ranked[sid],key=lambda c:(-c["pontuacao_verificadora"],-c["pontuacao_busca"],c["fonte_id"])):
            key=c["evento_id"] or c["fonte_id"]
            if key in seen:
                continue
            seen.add(key)
            row["sugestoes"].append(c)
            if len(row["sugestoes"])==top_k:
                break
        if not row["sugestoes"]:
            row["situacao"]="sem-comparacao"
        elif row["sugestoes"][0]["pontuacao_verificadora"]>=prisma_neural.STRONG_THRESHOLD:
            row["situacao"]="sugestao-forte-revisar"
        elif row["sugestoes"][0]["pontuacao_verificadora"]>=prisma_neural.REFERENCE_THRESHOLD:
            row["situacao"]="inconclusiva-revisar"
        else:
            row["situacao"]="sugestao-fraca-revisar"
    rows=list(result.values())
    return {"versao":1,"modelo":"V13","neuronios":[50,50],"treino_textos":training_size,
            "limiar_referencia":prisma_neural.REFERENCE_THRESHOLD,
            "limiar_forte":prisma_neural.STRONG_THRESHOLD,
            "total":len(rows),"situacoes":dict(Counter(r["situacao"] for r in rows)),
            "comparadas":sum(bool(r["sugestoes"]) for r in rows),"registros":rows,
            "observacao":"Sugestões experimentais por título contra resumos do acervo (domínio diferente do treino). Não são vereditos, validação independente, classificação de setor ou evidência de viés. Nenhuma fonte é excluída ou aprovada automaticamente."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fila",type=Path,default=QUEUE)
    p.add_argument("--saida",type=Path,default=ROOT/"triagem")
    args=p.parse_args()
    db=json.loads(CATALOG.read_text(encoding="utf-8"))
    queue=json.loads(args.fila.read_text(encoding="utf-8"))
    model,n=build_model()
    report=analyze(db,queue,model,n)
    report["hash_fila"]=hashlib.sha256(args.fila.read_bytes()).hexdigest()
    report["hash_acervo"]=hashlib.sha256(CATALOG.read_bytes()).hexdigest()
    args.saida.mkdir(parents=True,exist_ok=True)
    (args.saida/"triagem.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    (args.saida/"triagem.js").write_text("/* Gerado por scripts/triagem.py. */\nwindow.PRISMA_TRIAGEM = "+json.dumps(report,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c")+";\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="registros"},ensure_ascii=False,indent=2))

if __name__=="__main__":
    main()
