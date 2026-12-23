"""Avaliação exploratória com eventos inteiramente separados entre treino e teste."""
import json
from itertools import combinations
from pathlib import Path
from prisma_neural import train, suggest
from sklearn.metrics.pairwise import cosine_similarity
import numpy as np


def main():
    samples = json.loads((Path(__file__).parent / 'amostra_real.json').read_text(encoding='utf-8'))
    training = [a for a in samples if a['divisao'] == 'treino']
    testing = [a for a in samples if a['divisao'] == 'teste']
    assert not {a['evento'] for a in training} & {a['evento'] for a in testing}
    pairs = [{'a': a['id'], 'b': b['id'], 'relacionadas': a['evento'] == b['evento']}
             for a, b in combinations(training, 2)]
    model = train(training, pairs)
    result = suggest(model, testing, top_k=1)
    events = {a['id']: a['evento'] for a in testing}
    hits = sum(row['candidata'] is not None and events[row['origem']] == events[row['candidata']] for row in result)
    all_pairs = suggest(model, testing, top_k=len(testing)-1)
    positives = [r for r in all_pairs if r['candidata'] is not None and events[r['origem']] == events[r['candidata']]]
    negatives = [r for r in all_pairs if r['candidata'] is not None and events[r['origem']] != events[r['candidata']]]
    tp = sum(r['pontuacao_verificadora'] >= .5 for r in positives)
    fp = sum(r['pontuacao_verificadora'] >= .5 for r in negatives)
    vectors = model['vectorizer'].transform([a['texto'] for a in testing])
    sim = cosine_similarity(vectors)
    np.fill_diagonal(sim, -1)
    baseline = sum(testing[i]['evento'] == testing[j]['evento'] for i, j in enumerate(sim.argmax(axis=1)))
    print(json.dumps({'baseline_tfidf_top1': baseline, 'verificadora_limiar_experimental': 0.5,
                      'pares_positivos': len(positives), 'verdadeiros_positivos': tp,
                      'pares_negativos': len(negatives), 'falsos_positivos': fp,
                      'treino_noticias': len(training), 'treino_pares': len(pairs),
                      'teste_noticias': len(testing), 'acertos_top1': hits,
                      'resultados': result, 'observacao': 'Amostra pequena; resumos humanos de fontes reais; não valida eficácia geral.'},
                     ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
