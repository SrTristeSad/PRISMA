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

## Versão 10 e avaliação independente

A exploradora reduz o peso dos vetores aprendidos quando um dos textos tem
zero ou uma palavra conhecida, favorecendo a evidência textual direta.
A verificadora usa os mesmos 10 indicadores e 50 neurônios, mas reduz a
repetição dos positivos após o reforço dos negativos difíceis, buscando
aproximadamente quatro negativos por positivo. O corte 0,50 não mudou;
essa escolha foi avaliada somente nas partições dos 24 textos originais
de treinamento, antes de medir a nova amostra.

`amostra_independente.json` contém 20 resumos autorais, referentes a dez
acontecimentos fora da base original, com 14 URLs do grupo Globo
(ge, gshow e Memória Globo). Algumas duplas têm textos redigidos a partir
da mesma página; não são 20 reportagens integrais independentes.
A amostra inclui negativos difíceis (por exemplo, duas conquistas distintas
em Paris, duas finais de Libertadores e duas premiações distintas de cinema).
Os rótulos indicam o mesmo acontecimento específico, não apenas o mesmo tema.
O conjunto original permanece intacto; a nova amostra é somente de teste,
não entra em treino, ajuste de parâmetros ou vocabulário.

`python neural/avaliar_real.py --teste-externo neural/amostra_independente.json`
avalia essa amostra. A opção `--referencia` permite comparar com a versão
anterior por meio de um módulo Python local confiável. O CI fixa versões
das dependências com `constraints-ci.txt` e limita threads numéricas para
reduzir diferenças entre execuções; não garante equivalência binária.
As métricas incluem pares não avaliados para expor abstinências.

## Versão 11: ampliação do treino

`amostra_treino_ampliado.json` acrescenta 44 resumos autorais em 22 acontecimentos
e 11 setores, com 25 URLs de fontes Globo (ge, gshow, Memória Globo). A união
com a partição de treinamento original totaliza 68 textos, 34 acontecimentos.
Há duas descrições por acontecimento; várias derivam da mesma página de
cobertura, não de reportagens integrais independentes. O arquivo original
e as duas partições de teste permanecem intactos. O carregador verifica
IDs, acontecimentos, URLs e textos repetidos antes de aceitar a ampliação.

A exploradora amplia o vocabulário TF-IDF para até 1.024 palavras e 4.096
fragmentos de caracteres, mantendo a camada oculta de 50 neurônios.
A busca pondera a cobertura do vocabulário e a raridade de palavras no
lote de consulta (sem rótulos; o ranking pode variar conforme a coleção).

A verificadora conserva 10 entradas e 50 neurônios. Durante o treino,
três exploradoras auxiliares são ajustadas em partições separadas por
acontecimento, para extrair características de pares nunca vistos por
cada exploradora. Assim a verificadora pratica em vocabulário e fatos
novos, não apenas na representação de textos já usados para ajustar
a exploradora final. Apenas as duas redes finais são armazenadas.
O treinamento por partições é aplicado quando há grupos anotados
suficientes e ambos os rótulos; o CLI sem esses grupos usa seus pares
originais. O limiar de comparação continua 0,50. Há reforço de negativos
difíceis, regularização e cerca de dois negativos por positivo repetido.

```sh
python neural/validar_treino.py --particoes 3 --treino-ampliado neural/amostra_treino_ampliado.json
python neural/avaliar_real.py --treino-ampliado neural/amostra_treino_ampliado.json --teste-externo neural/amostra_independente.json
```

O CI compara a v10 treinada na base original, a v10 com dados ampliados e
a v11 com dados ampliados, mantendo os mesmos 20 textos externos. São
avaliações de desenvolvimento, não uma estimativa independente de uso
futuro, pois os resultados anteriores do conjunto externo já eram conhecidos.

## Versão 12: mais diversidade e comparação específica

A ampliação mantém todos os 44 resumos anteriores e acrescenta 44 resumos
sobre 22 outros acontecimentos em esporte, saúde, educação, ambiente,
agricultura, trabalho, cultura, tecnologia, infraestrutura e política.
A base de treinamento combinada passa de 68 para 112 textos e de 34 para
56 acontecimentos, com 13 setores catalogados na ampliação. As fontes
pertencem ao grupo Globo; alguns resumos do mesmo fato derivam da mesma
página de cobertura. Os textos não são cópias integrais das reportagens.
A classificação continua sendo por acontecimento específico, não por tema.

A exploradora mantém 50 neurônios ocultos e acrescenta ao ranking sinais
heurísticos de prefixos de palavras e termos iniciados por maiúsculas
(não são lematização ou reconhecimento de entidades). A verificadora
mantém seus 50 neurônios, usando 14 indicadores em vez de 10: os quatro
novos medem sobreposição de prefixos, sobreposição e conflito de termos
capitalizados, e cobertura do vocabulário. O treinamento da verificadora
usa duas organizações das partições por acontecimento (3 e 4 grupos);
o mesmo par pode gerar características diferentes em mais de uma
partição. As explorações auxiliares são temporárias e não aumentam
o número de redes armazenadas no modelo final. Os ajustes foram
comparados somente na validação do treino ampliado. O corte 0,50 não muda.

`amostra_independente_v12.json` é uma nova avaliação, com 14 resumos
de sete acontecimentos não presentes nos três arquivos anteriores.
Nenhum texto dessa amostra integra o treinamento nem foi usado para
selecionar os ajustes. O CI preserva as duas avaliações anteriores e
compara v11 e v12 usando o mesmo ambiente e os dados ampliados, além da
referência da v11 com seus 68 textos. O tamanho reduzido e os resumos
autorais não permitem inferir desempenho em acervos completos.

```sh
python neural/avaliar_real.py --treino-ampliado neural/amostra_treino_ampliado.json --teste-externo neural/amostra_independente_v12.json
```

## Versão 13: treinamento com exemplos semelhantes e negativos difíceis

São 142 resumos autorais baseados em fontes do grupo Globo, 71 acontecimentos
e 14 setores catalogados na ampliação. Foram acrescentados 30 textos sobre
15 acontecimentos, mantendo os três conjuntos de avaliação intactos. Alguns
pares são paráfrases da mesma página, não reportagens independentes.

A exploradora continua com 50 neurônios ocultos. Durante o treinamento, o
alvo de reconstrução combina a representação de cada texto com parte da
representação média das outras descrições do mesmo fato. As partições
separam acontecimentos inteiros, inclusive nesses alvos supervisionados.
O ranking acrescenta cobertura de prefixos e termos capitalizados.

A verificadora mantém 50 neurônios e usa 19 indicadores simétricos.
Os novos sinais medem cobertura e contagem suavizada de âncoras lexicais,
nomes compartilhados e coincidência de ano juntamente com conteúdo.
O ajuste usa pesos explícitos por exemplo, dando atenção extra a negativos
difíceis, sem descartar exemplos nem alterar o limiar fixo de 0,50.
As redes auxiliares existem apenas durante o treinamento.

O GitHub Actions executa somente quando solicitado. Compara v12 e v13,
incluindo resultados em dados ampliados e nas três avaliações reservadas.
Revocação é medida sobre todos os positivos, inclusive abstidos. A taxa
de falsos positivos usa todos os negativos possíveis como denominador.
A pontuação representa sugestão de identidade de acontecimento, não
veracidade, intenção editorial ou comprovação de manipulação.
Os três conjuntos já foram usados em avaliações anteriores, logo
não constituem uma validação externa inédita da v13.
