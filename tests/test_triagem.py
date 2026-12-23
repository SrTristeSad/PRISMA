import json
import sys
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from triagem import analyze, prepare
from acervo import empty, source_id

def item(path,titulo=None):
    url="https://g1.globo.com/"+path
    return {"id":source_id(url),"url":url,"titulo":titulo,"situacao":"revisao-pendente"}

class TriagemTests(unittest.TestCase):
    def setUp(self):
        self.db=json.loads((ROOT/"data/acervo.json").read_text())

    def test_known_exact_url_and_no_title_and_ad(self):
        source=self.db["fontes"][0]
        known={"id":source["id"],"url":source["url"],"situacao":"revisao-pendente"}
        queue=[known,item("saude/noticia/2025/01/01/teste.ghtml"),item("especial-publicitario/teste.ghtml","Título de material patrocinado")]
        report=analyze(self.db,queue,None,142)
        self.assertEqual(report["situacoes"],{"url-ja-cadastrada":1,"metadados-insuficientes":1,"formato-fora-da-triagem":1})
        self.assertEqual(report["comparadas"],0)

    def test_scores_deduplicate_events_not_sources(self):
        q=item("saude/noticia/2025/01/01/teste.ghtml","Campanha nacional de vacinação começa hoje")
        refs=self.db["registros"]
        a=refs[0]; b=next(r for r in refs[1:] if r["evento_id"]==a["evento_id"])
        c=next(r for r in refs if r["evento_id"]!=a["evento_id"])
        def scorer(model,texts,top_k):
            return [{"origem":"fila:"+q["id"],"candidata":"ref:"+r["id"],"semelhanca_exploradora":.8,
                     "pontuacao_busca":.8,"pontuacao_verificadora":score,
                     "prioridade_verificadora":"sugestão forte","aviso":None}
                    for r,score in [(a,.8),(b,.9),(c,.75)]]
        report=analyze(self.db,[q],None,142,scorer=scorer,contextual=False)
        self.assertEqual(report["comparadas"],1)
        row=report["registros"][0]
        self.assertEqual(row["situacao"],"sugestao-forte-revisar")
        self.assertEqual(len(row["sugestoes"]),2)
        self.assertEqual(row["sugestoes"][0]["pontuacao_verificadora"],.9)
        self.assertEqual(q["situacao"],"revisao-pendente")

    def test_context_can_hold_high_neural_score(self):
        from contexto import context, assess, document_frequency
        a=context("Temperatura máxima em Campos do Jordão")
        b=context("Fila de transplantes do InCor")
        evidence=assess(a,b,document_frequency([a,b]),2)
        self.assertFalse(evidence["compativel"])
        a=context("Enchentes em Recife causam alagamentos")
        b=context("Alagamentos e enchentes atingem Recife")
        evidence=assess(a,b,document_frequency([a,b]),2)
        self.assertTrue(evidence["compativel"])
        a=context("Enchentes de Recife em 2010")
        b=context("Enchentes de Recife em 2024")
        self.assertFalse(assess(a,b,document_frequency([a,b]),2)["compativel"])

    def test_reject_duplicate_or_invalid_identity(self):
        q=item("saude/noticia/2025/01/01/teste.ghtml","Título adequado para teste")
        with self.assertRaises(ValueError):
            prepare(self.db,[q,q])
        q["id"]="incorrect"
        with self.assertRaises(ValueError):
            prepare(self.db,[q])

if __name__=="__main__":
    unittest.main()
