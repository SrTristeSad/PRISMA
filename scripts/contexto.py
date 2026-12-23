"""Âncoras interpretáveis para triagem; não é NER nem verificação factual."""
import re
import unicodedata
from collections import Counter

STOP=set("""agora ainda antes apos aquele aquela aqui assim ate caso casos cidade cidades como contra coisa
dados dessa desse deste disso durante entre essa esse esta estas este estes estava estao estara
filho filhos horas hoje homem homens ja lado local locais maior mais menos mesma mesmo meses
muito muitos mulher mulheres nesta neste novos novo novas noticia noticias pais paises parte
passa pessoas pode podem primeiro primeiros primeira primeiras sobre segundo segunda sendo ser
sido situacao estado estados sempre semana seguinte tempo teve tinha todos todas trabalho
ultimos ultima ultimo vai veja video videos volta ano anos dia dias mundo brasil brasileira
brasileiro brasileiros brasileira governo afirma diz aponta informa suspeita suspeito suspeitos
policia presos prende preso apreende investigacao capital interior regiao municipios municipio
unidades unidade brasileira brasilia publica publicado globo gshow jornal reportagem natal
registrou registra registro recorde recordes acontece aconteceu deixa deixou foram havia""".split())

def norm(text):
    return "".join(c for c in unicodedata.normalize("NFKD",str(text or "").casefold()) if not unicodedata.combining(c))

def anchors(text):
    words=re.findall(r"[a-z]{5,}",norm(text))
    return {w[:-1] if w.endswith("s") and len(w)>5 else w for w in words if w not in STOP}

def years(text):
    return set(re.findall(r"\b(?:19|20)\d{2}\b",str(text or "")))

def metadata_terms(text,max_terms=18):
    """Somente palavras independentes em ordem alfabética, nunca a descrição original."""
    return sorted(anchors(text))[:max_terms]

def entities(text):
    # Heurística de nomes compostos; não confundir com reconhecimento de entidades validado.
    return sorted({m.group(0).strip() for m in re.finditer(r"\b[A-ZÁÀÂÃÉÊÍÓÔÕÚÇ][a-záàâãéêíóôõúç]+(?:\s+(?:d[aeo]s?\s+)?[A-ZÁÀÂÃÉÊÍÓÔÕÚÇ][a-záàâãéêíóôõúç]+)+",str(text or ""))})[:12]

def context(text,terms=(),places=(),section=None):
    return {"texto":text,"termos":sorted(anchors(text)|{w for t in terms for w in anchors(t)}),
            "anos_texto":sorted(years(text)),"nomes_sugeridos":entities(text),
            "locais_declarados":list(places or []),"editoria":section}

def document_frequency(contexts):
    count=Counter()
    for c in contexts:
        count.update(set(c["termos"]))
    return count

def assess(a,b,df,n):
    shared=set(a["termos"]) & set(b["termos"])
    rare=sorted(w for w in shared if df[w]<=max(3,int(n*.12)))
    ya,yb=set(a["anos_texto"]),set(b["anos_texto"])
    conflict=bool(ya and yb and ya.isdisjoint(yb))
    common_places=sorted(set(map(norm,a["locais_declarados"])) & set(map(norm,b["locais_declarados"])))
    common_names=sorted(set(map(norm,a["nomes_sugeridos"])) & set(map(norm,b["nomes_sugeridos"])))
    reasons=[]
    if len(shared)<2 or not rare:
        reasons.append("âncoras textuais insuficientes")
    if conflict:
        reasons.append("anos explícitos distintos; revisar contexto histórico")
    return {"compativel":not reasons,"motivos":reasons,"ancoras_compartilhadas":sorted(shared),
            "ancoras_distintivas":rare,"nomes_sugeridos_em_comum":common_names,
            "locais_declarados_em_comum":common_places,"anos_texto_distintos":conflict}
