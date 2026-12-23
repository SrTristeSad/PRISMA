import json
import gzip
import zlib
import sys
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from acervo import empty
from coletor import decode_response, MAX_BYTES, parse_xml, parse_article, candidate, in_scope, merge_queue, collect, public_url
from revisar_coleta import apply_reviews

FEED=b"""<rss version="2.0"><channel><item><title>Teste de metadados</title><link>https://g1.globo.com/saude/noticia/2025/02/03/teste.ghtml</link><pubDate>Mon, 03 Feb 2025 10:00:00 -0300</pubDate><description>Integra nao deve ser coletada</description></item></channel></rss>"""
SITEMAP=b"""<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:news="http://www.google.com/schemas/sitemap-news/0.9"><url><loc>https://g1.globo.com/saude/noticia/2025/02/03/teste.ghtml</loc><lastmod>2026-04-04</lastmod><news:news><news:publication_date>2025-02-03T10:00:00-03:00</news:publication_date><news:title>Teste</news:title></news:news></url><url><loc>https://g1.globo.com/economia/noticia/2024/01/01/teste.ghtml</loc><lastmod>2026-04-04</lastmod></url></urlset>"""
HTML=b"""<html><head><script type="application/ld+json">{"@type":"NewsArticle","headline":"Teste","datePublished":"2025-02-03T10:00:00-03:00","dateModified":"2026-01-01","author":{"name":"Autor"}}</script></head><body>Texto integral ignorado</body></html>"""

class FakeFetcher:
    requests=0
    budget=5
    def get(self,url,kind):
        self.requests+=1
        return SITEMAP

class CollectorTests(unittest.TestCase):
    def test_http_compression_and_limit(self):
        self.assertEqual(decode_response(gzip.compress(FEED),"gzip"),FEED)
        self.assertEqual(decode_response(zlib.compress(FEED),"deflate"),FEED)
        with self.assertRaises(ValueError):
            decode_response(gzip.compress(b"a"*(MAX_BYTES+1)),"gzip")
        try:
            import brotli
        except ImportError:
            return
        self.assertEqual(decode_response(brotli.compress(FEED),"br"),FEED)

    def test_feed_no_full_text(self):
        rows,children=parse_xml(FEED)
        self.assertEqual(children,[])
        self.assertEqual(rows[0]["data_publicacao"],"2025-02-03")
        self.assertNotIn("description",rows[0])

    def test_sitemap_lastmod_is_not_publication(self):
        rows,_=parse_xml(SITEMAP)
        self.assertEqual(rows[0]["data_publicacao"],"2025-02-03")
        self.assertIsNone(rows[1]["data_publicacao"])

    def test_xml_entities_rejected(self):
        with self.assertRaises(ValueError):
            parse_xml(b'<!DOCTYPE x [<!ENTITY a "x">]><x>&a;</x>')

    def test_metadata_ignores_body_and_update_date(self):
        result=parse_article(HTML)
        self.assertEqual({k:v for k,v in result.items() if k!="contexto"},{"titulo":"Teste","data_publicacao":"2025-02-03","origem_data":"metadados-artigo","autor":"Autor"})
        self.assertEqual(result["contexto"]["termos_metadados"],[])

    def test_context_only_derived_terms_and_explicit_places(self):
        html=b"""<meta property="og:type" content="article"><meta property="og:title" content="Teste"><meta property="og:description" content="Relato sobre enchentes e hospitais"><script type="application/ld+json">{"@type":"NewsArticle","contentLocation":{"name":"Recife"},"articleSection":"Saude"}</script><body>Texto secreto</body>"""
        result=parse_article(html)
        self.assertIn("enchente",result["contexto"]["termos_metadados"])
        self.assertEqual(result["contexto"]["locais_declarados"],["Recife"])
        self.assertNotIn("Texto secreto",json.dumps(result))
        self.assertNotIn("Relato sobre enchentes",json.dumps(result))

    def test_sector_and_year_filter(self):
        found,errors=collect(FakeFetcher(),["g1.globo.com"],["https://g1.globo.com/sitemap.xml"],"descobrir","2025-01-01","2025-12-31","saude",10,False,"2026-12-23")
        self.assertEqual(errors,[])
        self.assertEqual(len(found),1)
        self.assertEqual(found[0]["setor_sugerido"],"saude")

    def test_dedup_and_explicit_review(self):
        raw,_=parse_xml(FEED)
        c=candidate(raw[0],"https://g1.globo.com/rss/","2026-12-23")
        q=merge_queue([], [c,c],empty())
        self.assertEqual(len(q),1)
        self.assertEqual(merge_queue(q,[c],empty()),q)
        with self.assertRaises(ValueError):
            apply_reviews(empty(),q,[{"fonte_id":c["id"],"decisao":"aprovar","revisor":"teste"}])
        review={"fonte_id":c["id"],"decisao":"aprovar","revisor":"teste",
                "titulo_original":c["titulo"],"data_publicacao":c["data_publicacao"],
                "evento":{"id":"teste-2025","ano":2025,"precisao_data":"ano","rotulo":"Evento de teste","setor":"saude"},
                "resumo":"Resumo autoral de teste."}
        db,q=apply_reviews(empty(),q,[review])
        self.assertEqual(len(db["fontes"]),1)
        self.assertEqual(q[0]["situacao"],"aprovada")

    def test_unicode_sitemap_url(self):
        self.assertEqual(public_url("https://g1.globo.com/sitemap/Apuração/g1/sitemap.xml"),"https://g1.globo.com/sitemap/Apura%C3%A7%C3%A3o/g1/sitemap.xml")

    def test_disallowed_host(self):
        for url in ["http://g1.globo.com/robots.txt","https://g1.globo.com.evil.invalid/a","https://g1.globo.com@evil.invalid/a"]:
            with self.assertRaises(ValueError):
                public_url(url)

if __name__=="__main__":
    unittest.main()
