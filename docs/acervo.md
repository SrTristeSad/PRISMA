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

## Coletor sob demanda

O workflow **Coletar acervo PRISMA** tem seleção de domínio, período de publicação,
setor sugerido pelo caminho editorial, modo e limites. O modo descobrir lê os
sitemaps declarados em robots.txt (também aceita uma URL explícita de sitemap ou
RSS/Atom do próprio veículo). O modo enriquecer visita somente as fontes
já registradas, ou uma URL explicitamente fornecida. A coleta respeita regras
de robots.txt, limita requisições e tamanho, não segue redirecionamentos e
interrompe o host quando recebe 401, 403, 429 ou 503. Se robots não puder ser
consultado, não consulta artigos. Sitemaps externos, comprimidos, bloqueados
ou grandes demais não são contornados. Não copia o corpo da matéria.

Exemplo de execução local:

```sh
python scripts/coletor.py --modo descobrir --veiculo g1.globo.com --inicio 2025-01-01 --fim 2025-12-31 --setor saude --requisicoes 12 --limite 50
python scripts/coletor.py --modo enriquecer --veiculo memoriaglobo.globo.com --incluir-sem-data
```

Os resultados são **candidatos não avaliados**, em `coleta/pendentes.json`, e o
relatório em `coleta/relatorio.json` contabiliza erros de acesso. A opção
`publicar_fila` do workflow persiste apenas os candidatos na fila versionada
`data/coleta_pendente.json`; sem essa opção basta baixar o artefato para revisão.
Sitemap lastmod e data de atualização não são data de publicação; datas
extraídas de URL são indicações. Datas explicitamente fornecidas pelo feed
ou metadados do editor são preservadas com sua proveniência, não confirmadas
automaticamente no banco. O filtro temporal inclui datas de URL indicativas;
o setor sugerido não é uma classificação neural. A coleta limitada não
pretende cobrir todos os anos ou publicações.

### Revisão antes de inserir na linha do tempo

Copie a fila retornada para `data/coleta_pendente.json`, sem descartar decisões
anteriores. Crie um manifesto JSON contendo uma lista de decisões. Cada
decisão contém `fonte_id`, `decisao` ("aprovar" ou "rejeitar"), `revisor`.
A rejeição exige `justificativa`. Para uma nova fonte a aprovação exige
`evento` (ID, ano, precisão, rótulo e setor) e `resumo` autoral verificado.
Para fontes existentes, o evento já cadastrado é preservado. Inclua
`titulo_original`, `autor` e `data_publicacao` apenas quando revisados.
O ano do evento nunca é deduzido da data de publicação.

```sh
python scripts/revisar_coleta.py manifesto.json
python scripts/acervo.py validar
```

O comando valida vínculos e atualiza banco, fila e exportação. Nenhum registro
entra no treinamento V13 automaticamente. Atribuições editoriais e notas
de qualidade continuam fora da coleta.

## Triagem neural V13

O workflow **Triagem neural do acervo V13** pode completar títulos pendentes do
G1, treinar as duas redes com os 142 resumos de treino fixos e comparar os
candidatos com os resumos do acervo e outros títulos pendentes. A URL idêntica
é identificada antes da IA; publicidade e playlists conhecidas pela URL são
separadas, e títulos ausentes/insuficientes não são substituídos por slugs.
Cada candidato recebe até três sugestões distintas por acontecimento/fonte.
As sugestões são ordenadas pelo verificador; 0,50 e 0,70 são limiares operacionais
inalterados. A pontuação não é uma probabilidade calibrada nem uma nota editorial.
Títulos curtos diferem dos resumos de treinamento: esta execução não mede precisão
ou revocação porque os novos pares ainda não foram anotados.

```sh
python -m pip install -r neural/requirements.txt -c neural/constraints-ci.txt
python scripts/triagem.py --fila data/coleta_pendente.json
```

O arquivo `triagem/triagem.json` documenta a saída e hashes da fila/acervo. A opção
publicar salva o relatório e a exportação JS em `data/`, sem alterar o banco
documental aprovado. Abra `triagem.html` para inspecionar a última triagem publicada.
O relatório é um snapshot, não atualização em tempo real. A comparação em lote
está limitada a 500 textos nesta etapa porque o núcleo V13 usa matrizes NxN;
para escalar será necessário um índice de recuperação de candidatos. Nenhum
registro pendente é incorporado ao conjunto de treino ou à linha do tempo
por pontuação neural; a revisão humana existente continua exigida.

### Filtro contextual sobre V13

O núcleo e os 142 textos de treinamento não mudam. O coletor revisita fontes
sem contexto, extrai palavras independentes e ordenadas de descrições públicas
e palavras-chave, locais explicitamente declarados em contentLocation e editoria
quando disponíveis. Não persiste o texto da descrição nem o corpo da notícia.
Nomes compostos são heurísticas textuais, não reconhecimento de entidades
validado; setor e local não confirmam identidade de acontecimento. O ano de
publicação não é o ano do fato.

A entrada das redes permanece o título original, para isolar o efeito do filtro.
A camada contextual usa termos do título e dos metadados adicionais, bem como
os resumos de referência. Exige ao menos duas âncoras compartilhadas (uma
distintiva em relação à coleção) e retém pares com anos explícitos diferentes.
Essa regra é conservadora e pode reter relações verdadeiras. Os escores originais
são preservados e até três sugestões retidas de maior escore ficam auditáveis
por candidato. Não há exclusão ou aprovação automática.

`scripts/avaliar_contexto.py` compara o escore V13 >= 0,50 com e sem o filtro
nas três amostras reservadas já utilizadas em desenvolvimento. A revocação
inclui abstenções. Não confundir o número de retenções na fila não anotada
com falsos positivos medidos. O artefato inclui `avaliacao_contexto.json`.
