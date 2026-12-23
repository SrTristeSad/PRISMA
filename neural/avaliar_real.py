"""Avaliação exploratória com acontecimentos separados e pares únicos."""
import json
import argparse
import joblib
from itertools import combinations
from pathlib import Path

import numpy as np
from sklearn.metrics.pairwise import cosine_similarity
from prisma_neural import train, suggest, STRONG_THRESHOLD


def main():
    parser = argparse.ArgumentParser(description='Avaliação experimental com fontes documentadas')
    parser.add_argument('--modelo', help='Salvar modelo treinado em caminho local confiável')
    args = parser.parse_args()
    samples = json.loads((Path(__file__).parent / 'amostra_real.json').read_text(encoding='utf-8'))
    training = [a for a in samples if a['divisao'] == 'treino']
    testing = [a for a in samples if a['divisao'] == 'teste']
    assert not {a['evento'] for a in training} & {a['evento'] for a in testing}
    pairs = [{'a': a['id'], 'b': b['id'], 'relacionadas': a['evento'] == b['evento']}
             for a, b in combinations(training, 2)]
    model = train(training, pairs)
    if args.modelo:
        joblib.dump(model, args.modelo)
    events = {a['id']: a['evento'] for a in testing}
    results = suggest(model, testing, top_k=len(testing)-1)
    top = suggest(model, testing, top_k=1)
    hits = sum(r['candidata'] is not None and events[r['origem']] == events[r['candidata']] for r in top)
    unique = [r for r in results if r['candidata'] is not None and r['origem'] < r['candidata']]
    abstained = sum(1 for r in results if r['candidata'] is None)
    positives = [r for r in unique if events[r['origem']] == events[r['candidata']]]
    negatives = [r for r in unique if events[r['origem']] != events[r['candidata']]]
    total_positives = sum(a['evento'] == b['evento'] for a, b in combinations(testing, 2))
    total_pairs = len(testing) * (len(testing) - 1) // 2
    threshold = .5  # referência fixa, sem ajuste ao conjunto de teste
    tp = sum(r['pontuacao_verificadora'] >= threshold for r in positives)
    fp = sum(r['pontuacao_verificadora'] >= threshold for r in negatives)
    strong_tp = sum(r['pontuacao_verificadora'] >= STRONG_THRESHOLD for r in positives)
    strong_fp = sum(r['pontuacao_verificadora'] >= STRONG_THRESHOLD for r in negatives)
    vectors = model['vectorizer'].transform([a['texto'] for a in testing])
    sim = cosine_similarity(vectors)
    np.fill_diagonal(sim, -1)
    eligible = {r['origem'] for r in top if r['candidata'] is not None}
    for i, item in enumerate(testing):
        if item['id'] not in eligible:
            sim[:, i] = -1
    baseline = sum(testing[i]['evento'] == testing[sim[i].argmax()]['evento']
                   for i in range(len(testing)) if testing[i]['id'] in eligible and np.max(sim[i]) >= 0)
    print(json.dumps({'treino_noticias': len(training), 'treino_eventos': len({a['evento'] for a in training}),
                      'treino_pares': len(pairs), 'teste_noticias': len(testing),
                      'teste_eventos': len({a['evento'] for a in testing}), 'sem_comparacao': abstained,
                      'acertos_top1_exploradora': hits, 'baseline_tfidf_top1': baseline,
                      'noticias_comparaveis': len(eligible), 'pares_possiveis': total_pairs,
                      'pares_nao_avaliados': total_pairs - len(unique),
                      'positivos_nao_avaliados': total_positives - len(positives),
                      'verificadora_limiar_experimental': threshold, 'pares_unicos_positivos': len(positives),
                      'verdadeiros_positivos': tp, 'pares_unicos_negativos': len(negatives),
                      'falsos_positivos': fp, 'precisao': tp/(tp+fp) if tp+fp else None,
                      'revocacao_condicional': tp/len(positives) if positives else None,
                      'revocacao_sobre_todos_positivos': tp/total_positives if total_positives else None,
                      'limiar_conservador': STRONG_THRESHOLD,
                      'vp_conservador': strong_tp, 'fp_conservador': strong_fp,
                      'precisao_conservadora': strong_tp/(strong_tp+strong_fp) if strong_tp+strong_fp else None,
                      'revocacao_conservadora': strong_tp/total_positives if total_positives else None,
                      'resultados_top1': top,
                      'observacao': 'Amostra pequena de resumos autorais baseados em fontes reais; pontuação não é probabilidade calibrada.'},
                     ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
