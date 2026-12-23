"""Carregamento dos dados de treino e prevenção de cruzamento entre acontecimentos."""
from pathlib import Path
from prisma_neural import load_articles

ROOT = Path(__file__).resolve().parent

def training_data(additional=None):
    samples = load_articles(ROOT / 'amostra_real.json')
    training = [a for a in samples if a['divisao'] == 'treino']
    if additional is None:
        return training
    extra = load_articles(additional)
    independent = load_articles(ROOT / 'amostra_independente.json')
    fresh = load_articles(ROOT / 'amostra_independente_v12.json')
    reserved = samples + independent + fresh
    if any(a.get('divisao') != 'treino' or not a.get('evento') or not a.get('fonte') or not a.get('setor') for a in extra):
        raise ValueError('A ampliação deve conter apenas registros de treino com evento, setor e fonte.')
    for key in ('id', 'evento', 'fonte'):
        if {a[key] for a in reserved} & {a[key] for a in extra}:
            raise ValueError(f'A ampliação compartilha {key} com uma amostra existente.')
    if {a['texto'].strip().casefold() for a in reserved} & {a['texto'].strip().casefold() for a in extra}:
        raise ValueError('Texto repetido entre a ampliação e as amostras existentes.')
    return training + extra
