# PRISMA

**Observatório de cobertura jornalística e relações de poder** — acervo inicial e núcleo neural V13.

O projeto começa exclusivamente com o **Grupo Globo**, incluindo veículos jornalísticos, estrutura empresarial e governança da família Marinho. Analisa fatos verificáveis, enquadramentos e relações documentadas, sem presumir manipulação ou crime.

## Recortes
- Histórico institucional: **29/07/1925–23/12/2026**.
- Cobertura jornalística intensiva: **01/01/2000–23/12/2026**.
- Publicações novas: após essa data, com registro da data de captura.

## Primeira versão
- Site estático HTML/CSS/JavaScript, navegável localmente ou via GitHub Pages.
- Catálogo JSON versionado com acontecimentos, fontes únicas e resumos autorais; sem backend obrigatório.
- Filtros por setor, ano, veículo, recorte e busca textual; linha do tempo de acontecimentos ou datas das fontes.
- Fichas de notícias com links para as fontes e indicadores de incerteza.
- Critérios públicos em [docs/metodologia.md](docs/metodologia.md).

## Executar
Abra `index.html` no navegador. O catálogo pode ser atualizado e exportado sob demanda com `python scripts/acervo.py importar-amostras` ou `python scripts/acervo.py exportar`.

## Organização
- `index.html`: interface.
- `assets/style.css`: apresentação.
- `assets/app.js`: filtros, pesquisa e fichas.
- `data/acervo.json`: banco documental versionado; `data/acervo.js`: exportação gerada para o site local/Pages.
- `scripts/acervo.py`: importação idempotente, deduplicação por URL, validação e exportação.
- `data/noticias.js`: demonstração histórica, não usada no site.
- `docs/metodologia.md`: definições, critérios e limitações.
- `docs/arquitetura.md`: desenho do pipeline e eventual processamento distribuído.

## Integridade
Uma notícia negativa não implica erro jornalístico. Correlação não implica causalidade. Indícios sobre pessoas identificáveis devem ter fonte e revisão humana antes de qualquer publicação. Não reproduza matérias na íntegra sem autorização.

**Estado:** acervo inicial não representativo, importado das amostras neurais. Os resumos autorais não são transcrições de notícias; fontes e metadados ainda precisam de revisão editorial. Não há conclusões sobre viés.

## Redes neurais experimentais

O primeiro protótipo usa duas redes locais de 50 neurônios para sugerir e avaliar pares de notícias. Confira [instalação, exemplos e limitações](neural/README.md). As amostras de avaliação são resumos autorais baseados em fontes documentadas. O processamento acontece no servidor; GitHub Pages hospeda apenas o site estático.

## Acervo e linha do tempo

Veja [o modelo e o procedimento de atualização](docs/acervo.md). O ano do acontecimento e a data da publicação são campos distintos. As redes V13 permanecem inalteradas; o acervo não realimenta automaticamente o treinamento.
