# Redes neurais experimentais do PRISMA

Duas redes locais com uma camada escondida de 50 neurônios cada: um autoencoder que aprende a reconstruir TF-IDF e gera representações para propor pares semelhantes; e uma MLP supervisionada que avalia os pares a partir de exemplos revisados. As saídas são sugestões para revisão, não confirmação factual, identificação de manipulação, causalidade ou intenção. A pontuação da verificadora não é uma probabilidade calibrada.

## Instalação no Debian

A partir da raiz do repositório:

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r neural/requirements.txt
python neural/prisma_neural.py treinar --noticias neural/exemplo_noticias.json --pares neural/exemplo_pares.json --modelo /tmp/prisma-modelo.joblib
python neural/prisma_neural.py sugerir --noticias neural/exemplo_noticias.json --modelo /tmp/prisma-modelo.joblib --saida /tmp/prisma-sugestoes.json
```

Os exemplos são **fictícios** e servem apenas para testar o fluxo. Não medem qualidade do modelo. Para treinar com dados reais, use um JSON com lista de objetos com `id` único e `texto`; pares em outro JSON contêm IDs `a`, `b` e `relacionadas` booleano. Não usar resultados gerados automaticamente como rótulos confirmados. Sem `--pares`, a verificadora permanece não treinada e sua pontuação será `null`.

Avaliá-los em notícias e acontecimentos não usados no treinamento é necessário antes de confiar nas sugestões. Para produção, dividir dados por acontecimento e tempo, medir precisão e revocação e comparar com uma linha de base TF-IDF simples. O modelo aprende apenas dos dados disponíveis e não verifica fontes nem identifica intenção. Novos exemplos exigem novo treinamento. A versão inicial carrega as notícias e matrizes em memória e compara pares quadraticamente; não foi projetada para um acervo grande sem melhorias. Monitore consumo e tempo no servidor.

`joblib` usa pickle: **carregue apenas modelos gerados por você e fontes confiáveis**. Não coloque informações privadas em um repositório público.

GitHub guarda o código; GitHub Pages publica páginas estáticas, não executa este Python. O servidor executa o comando e produz JSON local; publicar ou integrar as sugestões ao site é etapa futura e deve passar por revisão. GitHub Actions pode executar tarefas temporárias, sem serviço permanente, sujeito às condições e limites da conta.


## Executar sob demanda no GitHub

Na página do repositório, abra **Actions → Análise neural manual → Run workflow**. Selecione a branch e os caminhos dos arquivos JSON existentes no repositório; os valores padrão usam somente exemplos fictícios. Deixe o caminho de pares vazio para executar sem verificadora treinada. Ao concluir, abra a execução e baixe o artefato **sugestoes-prisma**, que contém `sugestoes.json`. O processo termina automaticamente e não fica rodando continuamente.

Cada execução treina novos modelos com os dados indicados e gera sugestões. Ela não atualiza o site e não salva o modelo para a próxima execução; baixar o resultado ou integrá-lo após revisão é um passo separado. As execuções estão sujeitas à disponibilidade, aos limites da conta e à retenção dos artefatos do GitHub Actions.

## Avaliação com fontes reais

`python neural/avaliar_real.py` treina com 24 resumos autorais baseados em páginas do Memória Globo e testa com outros 16, de acontecimentos distintos. Os links e rótulos estão em `amostra_real.json`; são resumos, não transcrições de reportagens, e não compõem amostra representativa. O relatório inclui comparação TF-IDF e indicadores exploratórios da verificadora; pares invertidos são contados apenas uma vez. O workflow **Avaliação das redes** executa os testes sob demanda e fornece `avaliacao.json`. Textos sem palavras reconhecidas não recebem pontuação. Resultados não estão validados para produção e não mostram intenção ou manipulação.

A verificadora versão 2 combina sinais lexicais com a representação da exploradora e equilibra exemplos positivos e negativos durante o treinamento. O limiar 0,5 é apenas referência experimental; não está calibrado. Os modelos treinados anteriormente continuam utilizáveis, mas não ganham essas melhorias sem novo treinamento. A amostra foi escrita a partir de páginas do Memória Globo, não consiste nos textos originais nem representa a totalidade das notícias. A avaliação é pequena e pode falhar em casos novos; os resultados não servem como decisões automáticas.

Na versão 3, a busca combina a semelhança da rede e TF-IDF (pesos fixos de 0,3 e 0,7). A verificadora também recebe indicadores de anos iguais ou diferentes quando ambos aparecem no texto, sem assumir que isso prove o acontecimento. Modelos versões 1 e 2 continuam utilizáveis com suas características originais. Alguns acontecimentos do conjunto de teste já haviam sido observados na avaliação anterior; os três acontecimentos adicionados agora ainda não haviam sido usados naquela avaliação. Os exemplos são resumos manuais, o conjunto é pequeno e as classificações são rótulos manuais sujeitos a erros.

A versão 4 remove palavras comuns, aumenta a regularização e evita pontuar textos com menos de duas palavras reconhecidas. A avaliação informa quantos textos e pares ficaram sem comparação; a revocação condicional não inclui os pares ignorados. Alguns eventos reservados já foram usados em avaliações anteriores, então não formam um teste cego completamente novo. O workflow de avaliação salva o relatório e um modelo experimental treinado somente com o conjunto de treino em `avaliacao-redes`. Os arquivos joblib só devem ser carregados quando sua origem é confiável. Os resumos foram escritos manualmente a partir de fontes; não são os textos integrais nem um corpus representativo de notícias. Para obter generalização confiável são necessários mais exemplos reais revisados e novos testes independentes.

A versão 5 mantém a mesma divisão da amostra e usa também fragmentos de caracteres para reconhecer aproximações entre palavras. Uma palavra conhecida pode ser suficiente apenas em textos com outras palavras e fragmentos reconhecidos; textos totalmente desconhecidos ainda ficam sem classificação. As redes continuam com 50 neurônios cada. `python neural/validar_treino.py` faz validação em três grupos de acontecimentos apenas na partição de treino; o workflow salva esse relatório como `validacao-treino.json`. O conjunto de teste já foi consultado em desenvolvimentos anteriores: não é uma medição cega final. Pontuações são sugestões e necessitam de revisão humana.

Na versão 6, quando ambos os textos citam anos sem interseção, a pontuação de busca é multiplicada por 0,8 e o par recebe um aviso para revisão; isso não prova eventos diferentes, pois um mesmo acontecimento pode atravessar anos. A verificadora avalia os pares em uma única chamada de inferência; sua nota e limiar continuam experimentais. A amostra e suas divisões não foram alteradas. A mesma amostra já orientou ajustes repetidos, logo os números não são avaliação cega e são necessários dados independentes antes de uso confiável.
