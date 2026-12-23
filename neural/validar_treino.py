"""Validação por acontecimentos usando exclusivamente a partição de treino."""
import argparse
import json
from itertools import combinations
from pathlib import Path
from sklearn.model_selection import GroupKFold
from prisma_neural import train, suggest, STRONG_THRESHOLD
from dados_treino import training_data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--particoes', type=int, choices=(3, 4), default=3)
    parser.add_argument('--treino-ampliado', type=Path, help='Amostra adicional, exclusiva de treino')
    args = parser.parse_args()
    data = training_data(args.treino_ampliado)
    counts = {'textos': 0, 'acertos_top1': 0, 'abstencoes': 0, 'pares_positivos': 0,
              'verdadeiros_positivos': 0, 'pares_negativos': 0, 'falsos_positivos': 0,
              'limiar_conservador': STRONG_THRESHOLD, 'vp_conservador': 0, 'fp_conservador': 0}
    groups = [a['evento'] for a in data]
    for tr, va in GroupKFold(n_splits=args.particoes).split(data, groups=groups):
        training, validation = [data[i] for i in tr], [data[i] for i in va]
        assert not {a['evento'] for a in training} & {a['evento'] for a in validation}
        pairs = [{'a': a['id'], 'b': b['id'], 'relacionadas': a['evento'] == b['evento']}
                 for a, b in combinations(training, 2)]
        model = train(training, pairs)
        events = {a['id']: a['evento'] for a in validation}
        top = suggest(model, validation, 1)
        counts['textos'] += len(validation)
        counts['acertos_top1'] += sum(r['candidata'] is not None and events[r['origem']] == events[r['candidata']] for r in top)
        counts['abstencoes'] += sum(r['candidata'] is None for r in top)
        counts['pares_positivos'] += sum(a['evento'] == b['evento'] for a, b in combinations(validation, 2))
        counts['pares_negativos'] += sum(a['evento'] != b['evento'] for a, b in combinations(validation, 2))
        for r in suggest(model, validation, len(validation) - 1):
            if r['candidata'] is None or r['origem'] >= r['candidata'] or r['pontuacao_verificadora'] < .5:
                continue
            if events[r['origem']] == events[r['candidata']]:
                counts['verdadeiros_positivos'] += 1
                counts['vp_conservador'] += r['pontuacao_verificadora'] >= STRONG_THRESHOLD
            else:
                counts['falsos_positivos'] += 1
                counts['fp_conservador'] += r['pontuacao_verificadora'] >= STRONG_THRESHOLD
    counts['amostra_treino_adicional'] = args.treino_ampliado.name if args.treino_ampliado else None
    counts['observacao'] = f'{args.particoes} partições por acontecimento, somente no treino; pontuação experimental 0,5.'
    print(json.dumps(counts, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
