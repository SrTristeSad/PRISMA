"""Coleta de metadados públicos, sem copiar textos integrais ou inferir acontecimentos."""
from __future__ import annotations

import argparse
import gzip
import io
import zlib
import json
import re
import time
from collections import Counter, deque
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit, urlunsplit, quote
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.robotparser import RobotFileParser
from xml.etree import ElementTree as ET

from acervo import ROOT, VEHICLES, canonical_url, source_id, date_hint, validate
from contexto import metadata_terms

AGENT = "PRISMA-acervo/1.0"
MAX_BYTES = 4 * 1024 * 1024
SECTIONS = {"saude": "saude", "ciencia": "ciencia", "ciencia-e-saude": "saude",
            "economia": "economia", "politica": "politica", "educacao": "educacao",
            "meio-ambiente": "ambiente", "natureza": "ambiente", "mundo": "internacional",
            "tecnologia": "tecnologia", "agro": "agricultura", "seguranca": "seguranca",
            "trabalho": "trabalho", "futebol": "esporte", "olimpiadas": "esporte",
            "cultura-pop": "cultura", "entretenimento": "cultura"}
NEWS = {"NewsArticle", "Article", "ReportageNewsArticle", "AnalysisNewsArticle", "BlogPosting"}
QUEUE = ROOT / "data/coleta_pendente.json"


def public_url(url):
    p = urlsplit(url)
    if p.scheme != "https" or p.netloc not in VEHICLES or not p.path:
        raise ValueError("URL fora da lista de veículos HTTPS")
    return urlunsplit((p.scheme,p.netloc,quote(p.path,safe="/%:@!$&'()*+,;=-._~"),quote(p.query,safe="/?%:@!$&'()*+,;=-._~"),""))


def article_url(url):
    url = canonical_url(url)
    path = urlsplit(url).path.lower()
    if not ("/noticia/" in path or "/post/" in path or path.endswith((".ghtml",".html"))):
        return None
    return url


def clean(value, limit=350):
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit] or None


def pubdate(value):
    if not isinstance(value, str):
        return None
    try:
        if re.match(r"^\d{4}-\d{2}-\d{2}(?:$|T| )", value):
            if len(value) == 10:
                return date.fromisoformat(value).isoformat()
            return datetime.fromisoformat(value.replace("Z","+00:00")).date().isoformat()
        return parsedate_to_datetime(value).date().isoformat()
    except (ValueError, TypeError, OverflowError, AttributeError):
        return None


def sector_for(url):
    path = urlsplit(url).path.strip("/").split("/")
    if path[0] in SECTIONS:
        return SECTIONS[path[0]]
    host = urlsplit(url).netloc
    return "esporte" if host == "ge.globo.com" else "cultura" if host == "gshow.globo.com" else "nao-classificado"


def decode_response(body, encoding):
    """Decodificar formatos HTTP comuns com limite também após descompressão."""
    encoding = (encoding or "identity").strip().lower()
    if len(body) > MAX_BYTES:
        raise ValueError("Resposta comprimida excedeu o tamanho máximo")
    if encoding == "identity":
        data = body
    elif encoding in ("gzip", "x-gzip"):
        with gzip.GzipFile(fileobj=io.BytesIO(body)) as f:
            data = f.read(MAX_BYTES+1)
    elif encoding == "deflate":
        try:
            decoder = zlib.decompressobj()
            data = decoder.decompress(body, MAX_BYTES+1)
        except zlib.error:
            decoder = zlib.decompressobj(-zlib.MAX_WBITS)
            data = decoder.decompress(body, MAX_BYTES+1)
        if not decoder.eof or decoder.unconsumed_tail:
            raise ValueError("Resposta deflate incompleta ou acima do limite")
    elif encoding == "br":
        try:
            import brotli
        except ImportError as e:
            raise ValueError("Brotli indisponível; instale requirements-coleta.txt") from e
        decoder = brotli.Decompressor()
        chunks = []
        size = 0
        for i in range(0,len(body),256):
            chunk = decoder.process(body[i:i+256])
            size += len(chunk)
            if size > MAX_BYTES:
                raise ValueError("Resposta Brotli acima do limite")
            chunks.append(chunk)
        if not decoder.is_finished():
            raise ValueError("Resposta Brotli incompleta")
        data = b"".join(chunks)
    else:
        raise ValueError("Codificação de resposta não suportada: " + encoding)
    if len(data) > MAX_BYTES:
        raise ValueError("Resposta descomprimida excedeu o tamanho máximo")
    return data


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Fetcher:
    """Robots obrigatório (falha fechada), orçamento e intervalo global."""
    def __init__(self, budget=12, delay=1.5):
        self.budget, self.delay = budget, delay
        self.requests = 0
        self.last = 0.0
        self.opener = build_opener(NoRedirect())
        self.robots = {}
        self.blocked = set()

    def raw(self, url, kind):
        url = public_url(url)
        host = urlsplit(url).netloc
        if host in self.blocked:
            raise ValueError("Host suspenso após limite/erro de acesso")
        if self.requests >= self.budget:
            raise ValueError("Orçamento de requisições esgotado")
        time.sleep(max(0, self.delay - (time.monotonic() - self.last)))
        self.requests += 1
        try:
            with self.opener.open(Request(url,headers={"User-Agent": AGENT,"Accept": kind,"Accept-Encoding":"gzip, deflate, br"}),timeout=15) as response:
                if response.geturl() != url:
                    raise ValueError("Redirecionamento não autorizado")
                body = response.read(MAX_BYTES+1)
                return decode_response(body,response.headers.get("Content-Encoding","identity"))
        except HTTPError as exc:
            if exc.code in (401,403,429,503):
                self.blocked.add(host)
            raise
        finally:
            self.last = time.monotonic()

    def policy(self, host):
        if host not in self.robots:
            url = f"https://{host}/robots.txt"
            try:
                body = self.raw(url,"text/plain")
                if b"<html" in body.lower()[:512]:
                    raise ValueError("robots.txt inválido")
                robot = RobotFileParser(url)
                robot.parse(body.decode("utf-8",errors="replace").splitlines())
                self.robots[host] = robot
            except Exception:
                self.blocked.add(host)
                raise
        return self.robots[host]

    def get(self,url,kind="application/xml,text/xml,text/html"):
        url = public_url(url)
        robot = self.policy(urlsplit(url).netloc)
        if not robot.can_fetch(AGENT,url):
            raise ValueError("robots.txt não permite a coleta")
        # Se o site declara um intervalo maior, respeitá-lo, sem bloquear o runner indefinidamente.
        wait = robot.crawl_delay(AGENT) or robot.crawl_delay("*") or 0
        rate = robot.request_rate(AGENT) or robot.request_rate("*")
        if rate and rate.requests > 0:
            wait = max(wait, rate.seconds / rate.requests)
        if wait > 30:
            raise ValueError("Intervalo exigido pelo site excede operação interativa")
        saved = self.delay
        self.delay = max(saved,wait)
        try:
            return self.raw(url,kind)
        finally:
            self.delay = saved


def localname(tag):
    return tag.rsplit("}",1)[-1]


def child(node,name):
    return next((c for c in node if localname(c.tag)==name),None)


def value(node,name):
    item=child(node,name)
    return clean(item.text) if item is not None else None


def parse_xml(body):
    if re.search(br"<!\s*(?:DOCTYPE|ENTITY)",body,re.I) or b"\x00" in body:
        raise ValueError("XML com declaração não permitida")
    root=ET.fromstring(body)
    result=[]
    children=[]
    root_tag=localname(root.tag)
    if root_tag == "sitemapindex":
        children=[value(n,"loc") for n in root if localname(n.tag)=="sitemap"]
    elif root_tag == "urlset":
        for n in root:
            if localname(n.tag)!="url":
                continue
            news=child(n,"news")
            result.append({"url":value(n,"loc"),
                           "titulo":value(news,"title") if news is not None else None,
                           "data_publicacao":pubdate(value(news,"publication_date")) if news is not None else None,
                           "origem_data":"news-sitemap" if news is not None else None})
    elif root_tag in ("rss","feed"):
        channel=child(root,"channel") if root_tag=="rss" else root
        if channel is None:
            raise ValueError("Canal RSS ausente")
        for n in channel:
            if localname(n.tag) not in ("item","entry"):
                continue
            link=child(n,"link")
            if root_tag=="feed":
                link=next((c for c in n if localname(c.tag)=="link" and c.get("rel","alternate")=="alternate"),None)
            url=(link.get("href") or link.text) if link is not None else None
            when=pubdate(value(n,"pubDate") or value(n,"published"))
            result.append({"url":url,"titulo":value(n,"title"),
                           "data_publicacao":when,"origem_data":"feed" if when else None})
    else:
        raise ValueError("Formato de feed/sitemap não reconhecido")
    return result,[u for u in children if u]


class Metadata(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta={}
        self.ld=[]
        self.in_ld=False
        self.buffer=[]

    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag=="meta":
            key=attrs.get("property") or attrs.get("name") or attrs.get("itemprop")
            if key and attrs.get("content"):
                self.meta.setdefault(key.lower(),attrs["content"])
        if tag=="script" and attrs.get("type","").lower()=="application/ld+json":
            self.in_ld=True
            self.buffer=[]

    def handle_data(self,data):
        if self.in_ld:
            self.buffer.append(data)

    def handle_endtag(self,tag):
        if tag=="script" and self.in_ld:
            self.in_ld=False
            try:
                self.ld.append(json.loads("".join(self.buffer)))
            except (ValueError,RecursionError):
                pass


def parse_article(body):
    p=Metadata()
    p.feed(body.decode("utf-8",errors="replace"))
    pending=deque(p.ld)
    news=[]
    while pending:
        item=pending.popleft()
        if isinstance(item,list):
            pending.extend(item)
        elif isinstance(item,dict):
            types=item.get("@type",[])
            if isinstance(types,str):
                types=[types]
            if isinstance(types,list) and any(t in NEWS for t in types if isinstance(t,str)):
                news.append(item)
            if "@graph" in item:
                pending.append(item["@graph"])
    # Não usar datas de outras notícias presentes no grafo.
    obj=news[0] if len(news)==1 else {}
    m=p.meta
    if not obj and m.get("og:type") not in ("article","news"):
        raise ValueError("Página não identificada como artigo")
    when=pubdate(obj.get("datePublished")) or pubdate(m.get("article:published_time")) or pubdate(m.get("datepublished"))
    # Usar somente termos independentes de metadados públicos, sem persistir a descrição.
    desc=obj.get("description") or m.get("og:description") or m.get("description")
    terms=metadata_terms(desc) if isinstance(desc,str) else []
    kw=obj.get("keywords") or m.get("keywords")
    if isinstance(kw,list):
        kw=" ".join(x for x in kw if isinstance(x,str))
    if isinstance(kw,str):
        terms=sorted(set(terms)|set(metadata_terms(kw)))[:24]
    places=obj.get("contentLocation")
    if not isinstance(places,list):
        places=[places]
    places=[clean(x.get("name") if isinstance(x,dict) else x,100) for x in places if isinstance(x,(str,dict))]
    section=obj.get("articleSection") or m.get("article:section")
    context={"termos_metadados":terms,"locais_declarados":[x for x in places if x][:8],
             "editoria_declarada":clean(section,100) if isinstance(section,str) else None,
             "origem":"metadados-html"}
    author=obj.get("author")
    if isinstance(author,dict):
        author=author.get("name")
    elif isinstance(author,list):
        author=", ".join(a.get("name","") for a in author if isinstance(a,dict) and isinstance(a.get("name"),str))
    return {"titulo":clean(obj.get("headline") or m.get("og:title")),
            "data_publicacao":when,"origem_data":"metadados-artigo" if when else None,
            "autor":clean(author or m.get("author")),"contexto":context}


def candidate(raw, origin, today):
    url=article_url(raw.get("url") or "")
    if not url:
        return None
    when=pubdate(raw.get("data_publicacao"))
    if when and when>today:
        when=None
    return {"id":source_id(url),"url":url,"veiculo":VEHICLES[urlsplit(url).netloc],
            "titulo":clean(raw.get("titulo")),"autor":clean(raw.get("autor")),
            "data_publicacao":when,"origem_data":raw.get("origem_data") if when else None,
            "data_indicada_url":date_hint(url),"setor_sugerido":sector_for(url),
            "proveniencia":origin,"data_captura":today,"situacao":"revisao-pendente",
            **({"contexto":raw["contexto"]} if "contexto" in raw else {})}


def in_scope(c, start,end,sector,include_unknown):
    when=c["data_publicacao"] or c["data_indicada_url"]
    return (when is not None and start<=when<=end or when is None and include_unknown) and (
        sector=="todos" or c["setor_sugerido"]==sector)


def collect(fetcher, hosts, urls, mode, start,end,sector,limit,include_unknown,today):
    queue=deque()
    found={}
    errors=[]
    seen=set()
    # URLs explícitas são artigos no modo enriquecer, feeds/sitemaps no modo descobrir.
    for u in urls:
        queue.append(u)
    if mode=="descobrir" and not urls:
        for host in hosts:
            try:
                robot=fetcher.policy(host)
                queue.extend(robot.site_maps() or [])
            except Exception as e:
                errors.append({"url":f"https://{host}/robots.txt","erro":str(e)[:250]})
    while queue and len(found)<limit and fetcher.requests<fetcher.budget:
        u=queue.popleft()
        try:
            u=public_url(u)
            if urlsplit(u).netloc not in hosts or urlsplit(u).netloc in getattr(fetcher,"blocked",set()):
                continue
            if u in seen:
                continue
            seen.add(u)
            if mode=="enriquecer":
                candidates=[dict(parse_article(fetcher.get(u,"text/html")),url=u)]
                children=[]
            else:
                candidates,children=parse_xml(fetcher.get(u,"application/xml,text/xml,application/rss+xml"))
            # Priorizar mapas cujo nome contém o ano selecionado, sem inferir data de artigos.
            years={str(y) for y in range(int(start[:4]),int(end[:4])+1)}
            queue.extend(sorted(children,key=lambda x:not any(y in x for y in years)))
            for raw in candidates:
                try:
                    c=candidate(raw,u,today)
                    if c and urlsplit(c["url"]).netloc in hosts and in_scope(c,start,end,sector,include_unknown):
                        # Preferir um registro com metadados de publicação em vez de URL sem data.
                        previous=found.get(c["id"])
                        if previous is None or (not previous["data_publicacao"] and c["data_publicacao"]):
                            found[c["id"]]=c
                        if len(found)>=limit:
                            break
                except (ValueError,TypeError) as e:
                    errors.append({"url":str(raw.get("url"))[:250],"erro":str(e)[:250]})
        except Exception as e:
            errors.append({"url":str(u)[:250],"erro":str(e)[:250]})
    return list(found.values()),errors


def merge_queue(previous, incoming, catalog):
    known={s["id"] for s in catalog["fontes"]}
    result={x["id"]:x for x in previous}
    for c in incoming:
        c=dict(c)
        c["fonte_ja_cadastrada"]=c["id"] in known
        if c["id"] not in result:
            result[c["id"]]=c
        elif result[c["id"]]["situacao"]=="revisao-pendente":
            old=result[c["id"]]
            # Nunca substituir data explícita por ausência ou informação conflitante.
            for key in ("titulo","autor"):
                if not old.get(key) and c.get(key):
                    old[key]=c[key]
            if not old.get("data_publicacao") and c.get("data_publicacao"):
                old["data_publicacao"]=c["data_publicacao"]
                old["origem_data"]=c["origem_data"]
            if "contexto" in c:
                old["contexto"]=c["contexto"]
                old["proveniencia_contexto"]=c["proveniencia"]
                old["data_captura_contexto"]=c["data_captura"]
            old["fonte_ja_cadastrada"]=c["fonte_ja_cadastrada"]
    return sorted(result.values(),key=lambda x:x["id"])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--modo",choices=("descobrir","enriquecer"),default="descobrir")
    p.add_argument("--veiculo",choices=(*VEHICLES,"todos"),default="g1.globo.com")
    p.add_argument("--inicio",default="2000-01-01")
    p.add_argument("--fim",default=date.today().isoformat())
    p.add_argument("--setor",choices=sorted(set(SECTIONS.values())|{"todos","nao-classificado"}),default="todos")
    p.add_argument("--limite",type=int,default=50)
    p.add_argument("--requisicoes",type=int,default=12)
    p.add_argument("--incluir-sem-data",action="store_true")
    p.add_argument("--url",action="append",default=[])
    p.add_argument("--saida",type=Path,default=ROOT/"coleta")
    args=p.parse_args()
    if not (1<=args.limite<=500 and 1<=args.requisicoes<=60):
        p.error("Limite de fontes: 1–500; requisições: 1–60")
    start,end=date.fromisoformat(args.inicio),date.fromisoformat(args.fim)
    if start>end or start.year<1925 or end>date.today():
        p.error("Período inválido")
    hosts=list(VEHICLES) if args.veiculo=="todos" else [args.veiculo]
    db=json.loads((ROOT/"data/acervo.json").read_text(encoding="utf-8"))
    validate(db)
    previous=json.loads(QUEUE.read_text(encoding="utf-8")) if QUEUE.exists() else []
    urls=args.url
    if args.modo=="enriquecer" and not urls:
        # Priorizar as fontes descobertas ainda sem título, antes do catálogo antigo.
        eligible=[c for c in previous if c["situacao"]=="revisao-pendente"
                  and urlsplit(c["url"]).netloc in hosts and (not c.get("titulo") or "contexto" not in c)
                  and not any(part in urlsplit(c["url"]).path for part in ("/especial-publicitario/", "/playlist/"))]
        urls=[c["url"] for c in eligible]
        urls+= [s["url"] for s in db["fontes"] if urlsplit(s["url"]).netloc in hosts and not s["data_publicacao"]]
        urls=list(dict.fromkeys(urls))
    fetcher=Fetcher(args.requisicoes)
    today=datetime.now(timezone.utc).date().isoformat()
    incoming,errors=collect(fetcher,hosts,urls,args.modo,start.isoformat(),end.isoformat(),args.setor,args.limite,args.incluir_sem_data,today)
    merged=merge_queue(previous,incoming,db)
    args.saida.mkdir(parents=True,exist_ok=True)
    (args.saida/"pendentes.json").write_text(json.dumps(merged,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    known={s["id"] for s in db["fontes"]}
    report={"modo":args.modo,"periodo":[args.inicio,args.fim],"setor":args.setor,"veiculos":hosts,
            "requisicoes":fetcher.requests,"encontradas":len(incoming),"novas_no_acervo":sum(c["id"] not in known for c in incoming),
            "fila_total":len(merged),"datas_publicacao_informadas":sum(bool(c["data_publicacao"]) for c in incoming),
            "setores":dict(Counter(c["setor_sugerido"] for c in incoming)),"falhas":errors,
            "contextos_com_termos":sum(bool(c.get("contexto",{}).get("termos_metadados")) for c in incoming),
            "observacao":"Amostra limitada, metadados pendentes de revisão. Nenhuma ausência na coleta significa ausência de cobertura."}
    (args.saida/"relatorio.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=="__main__":
    main()
