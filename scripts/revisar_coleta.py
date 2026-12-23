"""Aplicar decisões humanas explícitas à fila de metadados do coletor."""
import argparse
import copy
import json
from pathlib import Path
from acervo import ROOT, CATALOG, EXPORT, canonical_url, source_id, validate, export_text
from coletor import QUEUE, pubdate

def apply_reviews(db, queue, reviews):
    db,queue=copy.deepcopy(db),copy.deepcopy(queue)
    pending={c["id"]:c for c in queue}
    sources={s["id"]:s for s in db["fontes"]}
    events={e["id"]:e for e in db["eventos"]}
    records={r["id"]:r for r in db["registros"]}
    for review in reviews:
        c=pending[review["fonte_id"]]
        if not str(review.get("revisor","")).strip():
            raise ValueError("Revisor obrigatório")
        if c["situacao"]!="revisao-pendente":
            raise ValueError("Fonte já revisada")
        if review["decisao"]=="rejeitar":
            if not str(review.get("justificativa","")).strip():
                raise ValueError("Justificativa obrigatória")
            c.update(situacao="rejeitada",revisao=review)
            continue
        if review["decisao"]!="aprovar":
            raise ValueError("Decisão desconhecida")
        if canonical_url(c["url"])!=c["url"] or source_id(c["url"])!=c["id"]:
            raise ValueError("Fonte inválida")
        source=sources.get(c["id"])
        if source is None:
            event=review.get("evento")
            summary=review.get("resumo")
            if not isinstance(event,dict) or not isinstance(summary,str) or not summary.strip():
                raise ValueError("Novas fontes exigem evento e resumo autoral revisados")
            if event["id"] in events and event!=events[event["id"]]:
                raise ValueError("Evento existente diverge; reutilize seu registro")
            events.setdefault(event["id"],event)
            source={"id":c["id"],"url":c["url"],"veiculo":c["veiculo"],
                    "titulo_original":None,"autor":None,"data_publicacao":None,
                    "data_indicada_url":c["data_indicada_url"],"data_captura":None,
                    "verificacao":"metadados-pendentes"}
            sources[c["id"]]=source
            rid="coleta-"+c["id"]+"-"+event["id"]
            records[rid]={"id":rid,"evento_id":event["id"],"fonte_id":c["id"],"resumo":summary,
                          "tipo":"resumo-autoral","origem":"data/coleta_pendente.json",
                          "divisao_origem":None,"url_origem":c["url"]}
        # Apenas valores confirmados explicitamente no manifesto humano.
        for key in ("titulo_original","autor","data_publicacao"):
            if key in review and review[key] is not None:
                if key=="data_publicacao" and pubdate(review[key])!=review[key]:
                    raise ValueError("Data de publicação precisa ser ISO YYYY-MM-DD")
                source[key]=review[key]
        source["data_captura"]=c["data_captura"]
        source["verificacao"]="metadados-revisados"
        source["revisor"]=review["revisor"]
        source["proveniencia_coleta"]=c["proveniencia"]
        c.update(situacao="aprovada",revisao=review)
    for key,items in (("fontes",sources),("eventos",events),("registros",records)):
        db[key]=sorted(items.values(),key=lambda x:x["id"])
    validate(db)
    return db,queue

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifesto",type=Path)
    args=p.parse_args()
    db=json.loads(CATALOG.read_text(encoding="utf-8"))
    queue=json.loads(QUEUE.read_text(encoding="utf-8"))
    reviews=json.loads(args.manifesto.read_text(encoding="utf-8"))
    db,queue=apply_reviews(db,queue,reviews)
    CATALOG.write_text(json.dumps(db,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    EXPORT.write_text(export_text(db),encoding="utf-8")
    QUEUE.write_text(json.dumps(queue,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(validate(db),ensure_ascii=False))

if __name__=="__main__":
    main()
