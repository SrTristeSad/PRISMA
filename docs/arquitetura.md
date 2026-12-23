# Arquitetura inicial

## Fase 0: portal estático
O navegador carrega `index.html`, `assets/app.js` e a exportação gerada `data/acervo.js` sem instalações. O banco documental `data/acervo.json` possui eventos, fontes e resumos autorais separados. O núcleo V13 existe à parte e não é executado pelo navegador. Não há captura automática nesta fase.

## Fase 1: coleta documentada
Um pipeline externo transforma URLs e metadados em registros JSON com data de captura, fonte e trilha de auditoria. Respeitar robots.txt, termos de uso, limites de acesso e direito autoral. Armazenar links e trechos mínimos licenciados em vez de reproduzir artigos integralmente.

## Fase 2: evidências e revisão
Modelo proposto: `evento` 1:N `noticias`; `noticia` 1:N `afirmacoes`; `afirmacao` N:M `fontes`; `avaliacao` versionada por revisor. Publicação exige validação humana.

## Fase 3: rede distribuída opcional
Servidor Debian como coordenador, Redis para fila e PostgreSQL para histórico. Celulares Android como workers voluntários de tarefas independentes (extração permitida, deduplicação, identificação de entidades) com autenticação, TLS, jobs idempotentes e limite de CPU/bateria/rede. **Não** começar treinando uma única rede neural em 50 aparelhos; validar 2–3 workers antes de escalar.

## Fase 4: atualização pública
Exportar snapshots assinados e versionados para o site HTML; acrescentar busca em grandes acervos apenas quando necessária. Nunca publicar resultados automatizados como fatos estabelecidos sem revisão.
