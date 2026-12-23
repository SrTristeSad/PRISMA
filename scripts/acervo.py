"""Catálogo versionável do PRISMA. Não altera os arquivos de treinamento."""
import argparse
import hashlib
import json
import re
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "data/acervo.json"
EXPORT = ROOT / "data/acervo.js"
SAMPLES = ("amostra_real.json", "amostra_treino_ampliado.json",
           "amostra_independente.json", "amostra_independente_v12.json")
VEHICLES = {"ge.globo.com": "ge", "gshow.globo.com": "gshow",
            "memoriaglobo.globo.com": "Memória Globo", "g1.globo.com": "g1",
            "oglobo.globo.com": "O Globo", "globoplay.globo.com": "Globoplay"}
SECTORS = {
    "brumadinho-2019": "ambiente", "mariana-2015": "ambiente",
    "enchentes-rs-2024": "ambiente", "serrana-2011": "ambiente",
    "rio-2010": "ambiente", "pe-2010": "ambiente", "petropolis-2022": "ambiente",
    "covid-2020": "saude", "microcefalia-zika-2015": "saude",
    "chapecoense-2016": "transporte", "gol-2006": "transporte", "tam-2007": "transporte",
    "ninho-2019": "esporte", "kiss-2013": "seguranca",
    "eleicao-2014": "politica", "eleicao-2018": "politica", "eleicao-2022": "politica",
    "impeachment-2016": "politica", "brasilia-2023": "instituicoes",
    "greve-2018": "trabalho", "protestos-2013": "instituicoes",
    "apagao-nacional-2009": "infraestrutura", "missao-espacial-pontes-2006": "ciencia",
    "plano-real-1994": "economia", "terremoto-haiti-2010": "ambiente",
    "eleicao-presidencial-brasil-2002": "politica", "bem-amado-tv-cores-1973": "cultura",
}
def empty():
    return {"versao": 1, "recorte": {"historico_inicio": 1925, "intensivo_inicio": 2000},
            "eventos": [], "fontes": [], "registros": []}

def canonical_url(url):
    p = urlsplit(url)
    if p.scheme != "https" or p.netloc not in VEHICLES or not p.path:
        raise ValueError(f"Fonte fora do escopo autorizado: {url}")
    # AMP e parâmetros de rastreamento não criam uma segunda publicação.
    path = re.sub(r"^/google/amp/", "/", p.path).rstrip("/")
    return urlunsplit(("https", p.netloc, path, "", ""))

def date_hint(url):
    # Somente uma data completa em caminhos editoriais; não é confirmação de publicação.
    m = re.search(r"/(?:noticia|post)/(\d{4})/(\d{2})/(\d{2})(?:/|$)", urlsplit(url).path)
    if m:
        try:
            return date(*map(int, m.groups())).isoformat()
        except ValueError:
            pass
    return None

def source_id(url):
    return "fonte-" + hashlib.sha256(url.encode()).hexdigest()[:24]

def infer_sector(row):
    event = row["evento"]
    host = urlsplit(row["fonte"]).netloc
    return row.get("setor") or SECTORS.get(event) or (
        "esporte" if host == "ge.globo.com" else "cultura" if host == "gshow.globo.com" else "nao-classificado"
    )

def index(records):
    result = {}
    for row in records:
        key = row.get("id")
        if not isinstance(key, str) or not key or key in result:
            raise ValueError("ID inválido ou duplicado")
        result[key] = row
    return result

def validate(db):
    if db["versao"] != 1:
        raise ValueError("Versão de catálogo desconhecida")
    events, sources, records = (index(db[k]) for k in ("eventos", "fontes", "registros"))
    urls = set()
    for s in sources.values():
        url = canonical_url(s["url"])
        if url != s["url"] or url in urls or source_id(url) != s["id"]:
            raise ValueError("Fonte duplicada ou ID/URL inválido")
        urls.add(url)
        if s["veiculo"] != VEHICLES[urlsplit(url).netloc]:
            raise ValueError("Veículo incompatível com fonte")
        for key in ("data_publicacao", "data_indicada_url", "data_captura"):
            if s.get(key) is not None:
                if date.fromisoformat(s[key]).isoformat() != s[key]:
                    raise ValueError("Data inválida")
        if s.get("data_indicada_url") != date_hint(url):
            raise ValueError("Data de URL inconsistente")
    for e in events.values():
        if type(e["ano"]) is not int or not 1925 <= e["ano"] <= 2100 or not e["setor"]:
            raise ValueError("Ano ou setor inválido")
        if not e["rotulo"].strip():
            raise ValueError("Evento sem rótulo")
    for r in records.values():
        if r["evento_id"] not in events or r["fonte_id"] not in sources:
            raise ValueError("Referência órfã")
        if r["tipo"] != "resumo-autoral" or not r["resumo"].strip() or not r["origem"]:
            raise ValueError("Registro sem proveniência")
        if canonical_url(r["url_origem"]) != sources[r["fonte_id"]]["url"]:
            raise ValueError("URL de origem incompatível")
    if {r["evento_id"] for r in records.values()} != set(events) or {r["fonte_id"] for r in records.values()} != set(sources):
        raise ValueError("Evento ou fonte sem registro")
    return {"eventos": len(events), "fontes": len(sources), "resumos": len(records),
            "datas_confirmadas": sum(bool(s.get("data_publicacao")) for s in sources.values()),
            "datas_indicadas_url": sum(bool(s.get("data_indicada_url")) for s in sources.values())}

def import_samples(db):
    events, sources, records = (index(db[k]) for k in ("eventos", "fontes", "registros"))
    for filename in SAMPLES:
        for row in json.loads((ROOT / "neural" / filename).read_text(encoding="utf-8")):
            event = row["evento"]
            year = int(event.rsplit("-", 1)[1])
            url = canonical_url(row["fonte"])
            sid = source_id(url)
            events.setdefault(event, {"id": event, "ano": year, "precisao_data": "ano",
                                      "rotulo": event.rsplit("-", 1)[0].replace("-", " "),
                                      "setor": infer_sector(row)})
            sources.setdefault(sid, {"id": sid, "url": url,
                "veiculo": VEHICLES[urlsplit(url).netloc], "titulo_original": None,
                "autor": None, "data_publicacao": None, "data_indicada_url": date_hint(url),
                "data_captura": None, "verificacao": "metadados-pendentes"})
            rid = "amostra-" + row["id"]
            entry = {"id": rid, "evento_id": event, "fonte_id": sid, "resumo": row["texto"],
                     "tipo": "resumo-autoral", "origem": "neural/" + filename,
                     "divisao_origem": row["divisao"], "url_origem": row["fonte"]}
            if rid in records and records[rid] != entry:
                raise ValueError("Conflito de registro: " + rid)
            records[rid] = entry
    for key, items in zip(("eventos", "fontes", "registros"), (events, sources, records)):
        db[key] = sorted(items.values(), key=lambda x: x["id"])
    return db

def export_text(db):
    # JS local para funcionar também abrindo index.html sem servidor.
    return "/* Gerado por scripts/acervo.py. Não editar. */\nwindow.PRISMA_ACERVO = " + json.dumps(db, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c") + ";\n"

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("acao", choices=("importar-amostras", "validar", "exportar"))
    args = p.parse_args()
    db = json.loads(CATALOG.read_text(encoding="utf-8")) if CATALOG.exists() else empty()
    if args.acao == "importar-amostras":
        db = import_samples(db)
        validate(db)
        CATALOG.write_text(json.dumps(db, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(validate(db), ensure_ascii=False))
    if args.acao in ("importar-amostras", "exportar"):
        EXPORT.write_text(export_text(db), encoding="utf-8")
    elif not CATALOG.exists() or not EXPORT.exists() or EXPORT.read_text(encoding="utf-8") != export_text(db):
        raise SystemExit("Exportação ausente ou desatualizada. Execute exportar.")

if __name__ == "__main__":
    main()
