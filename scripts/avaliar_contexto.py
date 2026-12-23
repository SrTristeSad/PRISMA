"""Comparação fixa V13 versus filtro contextual em amostras reservadas."""
import json
from pathlib import Path
from itertools import combinations
from triagem import build_model, ROOT, prisma_neural
from contexto import context, document_frequency, assess

def evaluate(model,items):
    ctx={x["id"]:context(x["texto"]) for x in items}
    events={x["id"]:x["evento"] for x in items}
    df=document_frequency(ctx.values())
    scores=prisma_neural.suggest(model,items,top_k=len(items)-1)
    totals={"positivos":0,"negativos":0,"vp_v13":0,"fp_v13":0,"vp_contexto":0,"fp_contexto":0}
    totals["positivos"]=sum(a["evento"]==b["evento"] for a,b in combinations(items,2))
    totals["negativos"]=len(items)*(len(items)-1)//2-totals["positivos"]
    seen=set()
    for row in scores:
        a,b=row["origem"],row["candidata"]
        if b is None or row["pontuacao_verificadora"] is None:
            continue
        key=tuple(sorted((a,b)))
        if key in seen:
            continue
        seen.add(key)
        if row["pontuacao_verificadora"]<.5:
            continue
        name="vp" if events[a]==events[b] else "fp"
        totals[name+"_v13"]+=1
        if assess(ctx[a],ctx[b],df,len(items))["compativel"]:
            totals[name+"_contexto"]+=1
    return totals

def main():
    model,_=build_model()
    sample_files=("amostra_real.json","amostra_independente.json","amostra_independente_v12.json")
    report={}
    for filename in sample_files:
        rows=json.loads((ROOT/"neural"/filename).read_text(encoding="utf-8"))
        rows=[r for r in rows if r["divisao"]=="teste"]
        report[filename]=evaluate(model,rows)
    report["total"]={k:sum(v[k] for v in report.values()) for k in next(iter(report.values()))}
    report["observacao"]="Avaliações reservadas já utilizadas em versões anteriores, não teste inédito. Filtro aplicado aos pares com escore V13 >= 0,50; as abstenções contam como falsos negativos se positivas."
    output=ROOT/"triagem"/"avaliacao_contexto.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=="__main__":
    main()
