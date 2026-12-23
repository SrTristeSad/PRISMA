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

## Versão 7

A exploradora passa a reconstruir tanto o vetor original quanto três cópias com
mascaramento aleatório de 15% das entradas, com semente fixa. O ranking combina
a representação neural, TF-IDF de palavras, TF-IDF de caracteres e sobreposição
de palavras normalizadas (inclusive palavras fora do vocabulário aprendido).
Anos explícitos distintos reduzem a pontuação, mas não eliminam a candidata.
Quando o vocabulário aprendido é insuficiente, duas palavras compartilhadas
mais evidência de caracteres permitem uma sugestão com aviso de vocabulário limitado.

A verificadora recebe também a sobreposição de palavras como entrada simétrica.
Ambas mantêm uma única camada escondida de 50 neurônios. Os ajustes foram
comparados em três partições por acontecimento nos 24 textos de treino;
os 16 textos de teste permanecem separados, embora já tenham sido usados em
avaliações de versões anteriores. Os modelos são experimentais, e resultados
nesse acervo pequeno não provam desempenho em notícias novas.

## Versão 8

A exploradora subtrai a resposta da camada escondida à entrada vazia, para
evitar que o viés compartilhado produza similaridade artificial. A busca
combina também trigramas de caracteres calculados diretamente das palavras
normalizadas, inclusive palavras inéditas no treino.

A verificadora troca as 106 entradas da v7 por 10 indicadores simétricos:
cossenos latente e lexical, sobreposição TF-IDF, coincidência e conflito entre
anos explícitos, similaridade de caracteres aprendida, sobreposição de palavras
e trigramas brutos, proporção compartilhada em relação ao texto menor e quantidade
de palavras comuns normalizada. Mantém 50 neurônios escondidos, como a exploradora.
O modelo continua experimental, não é um detector de intenção editorial.
Modelos anteriores permanecem com o caminho de inferência de sua versão.

Para comparar o comportamento em acontecimentos de treino separados, execute
`python neural/validar_treino.py --particoes 3` e
`python neural/validar_treino.py --particoes 4`. As duas configurações não são
amostras independentes entre si; nenhuma delas utiliza os 16 textos de teste.

## Versão 9

A busca da exploradora incorpora a proporção de palavras comuns em relação ao
texto menor (peso de 15%), preservando a representação neural e as demais
medidas. A verificadora mantém 10 entradas: troca a coincidência de ano por
sobreposição de palavras sem anos explícitos (o conflito de anos permanece).
No treinamento, o quarto mais semelhante dos pares negativos revisados
recebe duas repetições adicionais antes do balanceamento de classes.

As avaliações preservam a referência 0,50 e também relatam 0,70 como limiar
conservador, escolhido somente por validação interna do treino. A saída
`prioridade_verificadora` sinaliza sugestão forte (>=0,70), inconclusiva
(>=0,50 e <0,70) ou fraca (<0,50). Nenhuma faixa confirma fatos ou
intenção; todas exigem revisão humana. A pontuação não é probabilidade
calibrada. Aumentar o limiar pode deixar de priorizar pares realmente
relacionados; por isso são publicados os dois resultados.
