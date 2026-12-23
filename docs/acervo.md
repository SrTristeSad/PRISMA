# Acervo inicial e linha do tempo

O banco documental é versionado em JSON para funcionamento local e no GitHub Pages, sem banco de serviço permanente. Ele é independente do núcleo neural V13. Os arquivos de treinamento e teste são somente leitura para o importador.

## Modelo de dados

- **eventos**: ID estável, rótulo autoral, setor e ano do fato (precisão anual).
- **fontes**: ID calculado da URL canônica, veículo, título e autoria quando documentados, data de publicação confirmada (ou nula), indicação de data extraída da URL, data de captura e estado de revisão.
- **registros**: associação entre evento e fonte, resumo autoral, URL de origem, arquivo de proveniência e divisão original quando importada das amostras. Uma mesma publicação pode contextualizar mais de um evento; várias paráfrases não equivalem a várias publicações.

A importação inicial reaproveita 192 resumos de 96 acontecimentos e 121 URLs canônicas. As URLs são rastreáveis, não uma autenticação do conteúdo. Metadados ausentes não são inferidos do ano do evento. São 14 fontes com data indicada no caminho da URL, ainda sem confirmação independente; os demais campos de publicação ficam nulos. Não há coleta integral nem amostragem representativa do Grupo Globo.

## Atualização sob demanda

```sh
python scripts/acervo.py importar-amostras
python scripts/acervo.py validar
python -m unittest discover -s tests -p test_acervo.py
```

Importação idempotente, que preserva metadados já preenchidos e rejeita conflitos de IDs. Para acrescentar fontes externas manualmente, edite `data/acervo.json` com os mesmos campos, usando ID gerado por `source_id(canonical_url(url))` de `scripts/acervo.py`. Registre proveniência e deixe os valores desconhecidos nulos. Depois execute:

```sh
python scripts/acervo.py exportar
python scripts/acervo.py validar
```

O HTML carrega a cópia gerada `data/acervo.js`; não a edite diretamente. O validador rejeita IDs duplicados, URLs fora do escopo, datas inválidas, referências órfãs e exportação desatualizada. O arquivo JSON e a exportação devem ser publicados juntos.

## Navegação

- Visão pelo ano do acontecimento, inclusive retrospectivas históricas.
- Visão pela data da fonte, distinguindo datas confirmadas, indicadas em URL e desconhecidas.
- Busca textual, filtro por setor, veículo, recorte histórico anterior a 2000 ou intensivo a partir de 2000, e seleção do ano.
- Contadores de eventos, fontes únicas, resumos e publicações com data confirmada.
- Links para fontes e detalhes de proveniência de cada resumo.

O período institucional começa em 1925, mas o primeiro fato na amostra é de 1960. Anos vazios significam somente ausência de registros no catálogo. A linha do tempo não comprova volume de cobertura, intenção, omissão ou viés editorial. Nenhum crédito ou acusação é atribuído automaticamente.
