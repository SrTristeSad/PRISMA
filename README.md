# PRISMA

**Observatório de cobertura jornalística e relações de poder** — versão inicial 0.1.

O projeto começa exclusivamente com o **Grupo Globo**, incluindo veículos jornalísticos, estrutura empresarial e governança da família Marinho. Analisa fatos verificáveis, enquadramentos e relações documentadas, sem presumir manipulação ou crime.

## Recortes
- Histórico institucional: **29/07/1925–23/12/2026**.
- Cobertura jornalística intensiva: **01/01/2000–23/12/2026**.
- Publicações novas: após essa data, com registro da data de captura.

## Primeira versão
- Site estático HTML/CSS/JavaScript, navegável localmente ou via GitHub Pages.
- Arquivo JSON contendo notícias e evidências; sem backend obrigatório.
- Filtros por setor, data, veículo, tipo de evidência e busca textual.
- Fichas de notícias com links para as fontes e indicadores de incerteza.
- Critérios públicos em [docs/metodologia.md](docs/metodologia.md).

## Executar
Abra `index.html` no navegador. Para atualização automatizada futura, os dados poderão ser gerados por um coletor separado e publicados em `data/noticias.json` após validação.

## Organização
- `index.html`: interface.
- `assets/style.css`: apresentação.
- `assets/app.js`: filtros, pesquisa e fichas.
- `data/noticias.js`: dados iniciais de demonstração (não são evidências reais).
- `docs/metodologia.md`: definições, critérios e limitações.
- `docs/arquitetura.md`: desenho do pipeline e eventual processamento distribuído.

## Integridade
Uma notícia negativa não implica erro jornalístico. Correlação não implica causalidade. Indícios sobre pessoas identificáveis devem ter fonte e revisão humana antes de qualquer publicação. Não reproduza matérias na íntegra sem autorização.

**Estado:** protótipo com dados fictícios; nenhuma conclusão factual sobre a Globo foi apurada nesta versão.

## Redes neurais experimentais

O primeiro protótipo usa duas redes locais de 50 neurônios para sugerir e avaliar pares de notícias. Confira [instalação, exemplos e limitações](neural/README.md). Os dados incluídos são fictícios. O processamento acontece no servidor; GitHub Pages hospeda apenas o site estático.
