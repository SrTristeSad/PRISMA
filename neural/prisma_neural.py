#!/usr/bin/env python3
"""PRISMA: agrupamento experimental; modelos são sempre arquivos locais confiáveis."""
import argparse
from collections import Counter
import json
import re
import sys
import unicodedata
from pathlib import Path

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.neural_network import MLPClassifier, MLPRegressor
from sklearn.model_selection import GroupKFold

SEED = 42
REFERENCE_THRESHOLD = 0.5
STRONG_THRESHOLD = 0.7
STOPWORDS_PT = frozenset('a ao aos as com da das de do dos e em entre na nas no nos o os para pela pelo por que se um uma'.split())


def load_articles(path):
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(data, list) or len(data) < 2:
        raise ValueError('O arquivo deve conter uma lista com pelo menos duas notícias.')
    ids = set()
    for item in data:
        if not isinstance(item, dict) or not isinstance(item.get('id'), str) or not item['id'] or item['id'] in ids:
            raise ValueError('Cada notícia deve possuir id textual único e não vazio.')
        if not isinstance(item.get('texto'), str) or not item['texto'].strip():
            raise ValueError('Cada notícia deve possuir texto não vazio.')
        ids.add(item['id'])
    return data


def raw_tokens(text):
    normalized = unicodedata.normalize('NFKD', text.casefold())
    normalized = ''.join(c for c in normalized if not unicodedata.combining(c))
    return {word for word in re.findall(r'\b\w{3,}\b', normalized) if word not in STOPWORDS_PT}


def token_overlap(left, right):
    union = left | right
    return len(left & right) / len(union) if union else 0.0


def raw_word_overlap(a, b):
    return token_overlap(raw_tokens(a), raw_tokens(b))


def raw_char_grams(tokens):
    padded = (' ' + token + ' ' for token in tokens)
    return {word[i:i + 3] for word in padded for i in range(len(word) - 2)}


def prefix_tokens(tokens):
    # Aproximação morfológica simples, sem dicionário: não é lematização.
    return {w[:5] for w in tokens if len(w) >= 4 and w.isalpha()}


def name_tokens(text):
    # Heurística textual: maiúsculas fora do início de frase. Não é NER.
    result = set()
    for sentence in re.split(r'[.!?;]+', text):
        words = re.findall(r'\b[^\W\d_]+\b', sentence, flags=re.UNICODE)
        for w in words[1:]:
            if len(w) >= 3 and w[0].isupper():
                result.update(raw_tokens(w))
    return result


def compact_pair_features(a, b, x, y, raw_a, raw_b, char_similarity, version=8):
    """Indicadores simétricos, independentes das coordenadas latentes individuais."""
    words_a, words_b = raw_tokens(raw_a), raw_tokens(raw_b)
    denominator = np.linalg.norm(a) * np.linalg.norm(b)
    latent = float(a @ b / denominator) if denominator else 0.0
    lexical_cosine = float(x @ y)
    lexical_overlap = token_overlap(set(np.flatnonzero(x)), set(np.flatnonzero(y)))
    years_a = set(re.findall(r'\b(?:19|20)\d{2}\b', raw_a))
    years_b = set(re.findall(r'\b(?:19|20)\d{2}\b', raw_b))
    same_year = bool(years_a & years_b)
    different_years = bool(years_a and years_b and years_a.isdisjoint(years_b))
    common = len(words_a & words_b)
    shorter = min(len(words_a), len(words_b))
    content_overlap = token_overlap({w for w in words_a if not re.fullmatch(r'(?:19|20)\d{2}', w)},
                                    {w for w in words_b if not re.fullmatch(r'(?:19|20)\d{2}', w)})
    features = [
        latent, lexical_cosine, lexical_overlap, float(same_year) if version < 9 else content_overlap,
        float(different_years), float(char_similarity), token_overlap(words_a, words_b),
        token_overlap(raw_char_grams(words_a), raw_char_grams(words_b)),
        common / shorter if shorter else 0.0, common / (common + 3.0)
    ]
    if version >= 12:
        names_a, names_b = name_tokens(raw_a), name_tokens(raw_b)
        coverage = min(1., np.count_nonzero(x) / max(1,len(words_a)),
                       np.count_nonzero(y) / max(1,len(words_b)))
        features += [token_overlap(prefix_tokens(words_a), prefix_tokens(words_b)),
                     token_overlap(names_a, names_b),
                     float(bool(names_a and names_b and names_a.isdisjoint(names_b))),
                     coverage]
    if version >= 13:
        pa, pb = prefix_tokens(words_a), prefix_tokens(words_b)
        shared_prefix = len(pa & pb)
        names_a, names_b = name_tokens(raw_a), name_tokens(raw_b)
        shared_names = len(names_a & names_b)
        # Cobertura do texto mais curto e quantidade absoluta de âncoras.
        features += [shared_prefix / max(1, min(len(pa), len(pb))),
                     shared_prefix / (shared_prefix + 4.0),
                     shared_names / (shared_names + 1.0),
                     shared_names / max(1, min(len(names_a), len(names_b))),
                     float(same_year) * content_overlap]
    return np.array(features)


def pair_features(a, b, text_a=None, text_b=None, raw_a=None, raw_b=None, char_similarity=None, raw_overlap=None):
    features = np.concatenate((np.abs(a - b), a * b))
    if text_a is None or text_b is None:
        return features  # modelos versão 1
    lexical_cosine = float(text_a @ text_b)
    active_a, active_b = text_a > 0, text_b > 0
    union = np.count_nonzero(active_a | active_b)
    overlap = np.count_nonzero(active_a & active_b) / union if union else 0.0
    features = np.concatenate((features, [lexical_cosine, overlap]))
    if raw_a is not None and raw_b is not None:
        years_a = set(re.findall(r'\b(?:19|20)\d{2}\b', raw_a))
        years_b = set(re.findall(r'\b(?:19|20)\d{2}\b', raw_b))
        both = bool(years_a and years_b)
        features = np.concatenate((features, [float(both and bool(years_a & years_b)),
                                               float(both and years_a.isdisjoint(years_b))]))
    if char_similarity is not None:
        features = np.concatenate((features, [float(char_similarity)]))
    if raw_overlap is not None:
        features = np.concatenate((features, [float(raw_overlap)]))
    return features


def encode(bundle, articles):
    x = bundle['vectorizer'].transform([a['texto'] for a in articles]).toarray()
    # A camada escondida da exploradora é a representação aprendida de 50 neurônios.
    bias = bundle['explorer'].intercepts_[0]
    encoded = np.maximum(0, x @ bundle['explorer'].coefs_[0] + bias)
    if bundle.get('version', 1) >= 8:
        # Subtrair a resposta à entrada vazia elimina a similaridade produzida só pelo viés.
        encoded -= np.maximum(0, bias)
    return encoded


def held_out_pair_features(articles, pairs, max_features):
    """Extrair exemplos da verificadora em acontecimentos que a exploradora não viu.

    As redes auxiliares só existem durante o treinamento. Os grupos vêm dos
    acontecimentos anotados, nunca de dados de teste externos.
    """
    groups = [a.get('evento') for a in articles]
    if not all(isinstance(g, str) and g for g in groups) or len(set(groups)) < 3:
        return [], []
    features, labels = [], []
    unique = sorted(set(groups))
    randomized = np.random.default_rng(SEED).permutation(len(unique))
    group_codes = dict(zip(unique, randomized))
    shuffled_groups = [group_codes[g] for g in groups]
    partitions = list(GroupKFold(n_splits=3).split(articles, groups=groups))
    if len(unique) >= 4:
        partitions += list(GroupKFold(n_splits=4).split(articles, groups=shuffled_groups))
    for tr, va in partitions:
        subset = [articles[i] for i in tr]
        held = [articles[i] for i in va]
        helper = train(subset, [], max_features=max_features)
        texts = [a['texto'] for a in held]
        x = helper['vectorizer'].transform(texts).toarray()
        char_sim = cosine_similarity(helper['char_vectorizer'].transform(texts))
        emb = encode(helper, held)
        by_id = {a['id']: i for i, a in enumerate(held)}
        for pair in pairs:
            if pair['a'] not in by_id or pair['b'] not in by_id:
                continue
            i, j = by_id[pair['a']], by_id[pair['b']]
            features.append(compact_pair_features(emb[i], emb[j], x[i], x[j],
                                                  texts[i], texts[j], char_sim[i, j], version=13))
            labels.append(int(pair['relacionadas']))
    return features, labels


def train(articles, pairs, max_features=1024):
    vectorizer = TfidfVectorizer(lowercase=True, strip_accents='unicode', max_features=max_features,
                                 stop_words=list(STOPWORDS_PT),
                                 token_pattern=r'(?u)\b\w\w+\b')
    x = vectorizer.fit_transform([a['texto'] for a in articles]).toarray()
    # Autoencoder aprende a reconstruir vetores TF-IDF a partir da camada de 50 neurônios.
    explorer = MLPRegressor(hidden_layer_sizes=(50,), activation='relu', max_iter=400,
                            random_state=SEED, early_stopping=False)
    # Reconstruir também entradas mascaradas reduz a dependência de palavras isoladas.
    rng = np.random.default_rng(SEED)
    corrupted = [x * (rng.random(x.shape) >= 0.15) for _ in range(3)]
    # Reforço semântico: versões autorais do mesmo acontecimento partilham
    # um alvo de reconstrução suavizado. Nunca consultar textos externos.
    event_indices = {}
    for i, item in enumerate(articles):
        if item.get('evento'):
            event_indices.setdefault(item['evento'], []).append(i)
    target = x.copy()
    for indices in event_indices.values():
        if len(indices) > 1:
            target[indices] = .9 * x[indices] + .1 * x[indices].mean(axis=0)
    explorer.fit(np.vstack([x, *corrupted]), np.tile(target, (4, 1)))
    char_vectorizer = TfidfVectorizer(analyzer='char', ngram_range=(3, 5), strip_accents='unicode',
                                      lowercase=True, max_features=4096, dtype=np.float32)
    char_x = char_vectorizer.fit_transform([a['texto'] for a in articles])
    char_sim = cosine_similarity(char_x)
    bundle = {'version': 13, 'vectorizer': vectorizer, 'char_vectorizer': char_vectorizer,
              'explorer': explorer, 'verifier': None}
    if pairs:
        by_id = {a['id']: i for i, a in enumerate(articles)}
        embeddings = encode(bundle, articles)
        features, labels = [], []
        seen = set()
        for pair in pairs:
            left, right, label = pair.get('a'), pair.get('b'), pair.get('relacionadas')
            if left not in by_id or right not in by_id or left == right or type(label) is not bool:
                raise ValueError('Pares devem ter IDs distintos existentes e relacionadas booleano.')
            key = tuple(sorted((left, right)))
            if key in seen:
                raise ValueError('Par repetido: ' + ', '.join(key))
            seen.add(key)
            i, j = by_id[left], by_id[right]
            features.append(compact_pair_features(embeddings[i], embeddings[j], x[i], x[j],
                                                  articles[i]['texto'], articles[j]['texto'], char_sim[i, j], version=13))
            labels.append(int(label))
        if set(labels) != {0, 1}:
            raise ValueError('A verificadora precisa de exemplos relacionados e não relacionados.')
        held_features, held_labels = held_out_pair_features(articles, pairs, max_features)
        if set(held_labels) == {0, 1}:
            # A verificadora aprende pares fora da amostra da exploradora.
            features, labels = held_features, held_labels
            bundle['verifier_training'] = 'acontecimentos separados'
        else:
            bundle['verifier_training'] = 'pares originais'
        bundle['verifier_training_pairs'] = len(labels)
        bundle['verifier_training_positive'] = sum(labels)
        verifier = MLPClassifier(hidden_layer_sizes=(50,), activation='relu', max_iter=2000,
                                 alpha=0.05, random_state=SEED)
        # Pesos explícitos: nenhum negativo descartado; mais atenção aos
        # negativos lexicalmente próximos. Positivos têm peso total de 32%.
        matrix = np.asarray(features)
        labels = np.asarray(labels)
        positive = np.flatnonzero(labels == 1)
        negative = np.flatnonzero(labels == 0)
        hardness = matrix[negative, 1] + matrix[negative, 6] + matrix[negative, 14]
        weights = np.ones(len(labels))
        weights[negative] += 2.5 * hardness
        weights[positive] = weights[negative].sum() * (.32 / .68) / len(positive)
        weights *= len(weights) / weights.sum()
        verifier.fit(matrix, labels, sample_weight=weights)
        bundle['verifier'] = verifier
    return bundle


def verification_priority(score):
    """Faixas operacionais de revisão, não vereditos sobre os fatos."""
    if score is None:
        return None
    if score >= STRONG_THRESHOLD:
        return 'sugestão forte'
    if score >= REFERENCE_THRESHOLD:
        return 'inconclusiva'
    return 'sugestão fraca'


def suggest(bundle, articles, top_k=3):
    vectors = bundle['vectorizer'].transform([a['texto'] for a in articles])
    recognized = np.asarray(vectors.getnnz(axis=1)).ravel() > 0
    if bundle.get('version', 1) >= 4:
        # Uma única palavra reconhecida não basta para estabelecer contexto.
        recognized = np.asarray(vectors.getnnz(axis=1)).ravel() >= 2
    if bundle.get('version', 1) >= 5:
        char_vectors = bundle['char_vectorizer'].transform([a['texto'] for a in articles])
        char_counts = np.asarray(char_vectors.getnnz(axis=1)).ravel()
        word_counts = np.asarray(vectors.getnnz(axis=1)).ravel()
        enough_words = np.array([len(re.findall(r'\b\w{2,}\b', a['texto'])) >= 2 for a in articles])
        recognized = (word_counts >= 2) | ((word_counts >= 1) & (char_counts >= 4) & enough_words)
    embeddings = encode(bundle, articles)
    dense_vectors = vectors.toarray()
    similarity = cosine_similarity(embeddings)
    if bundle.get('version', 1) >= 8:
        similarity = np.clip(similarity, 0, 1)
    lexical_similarity = cosine_similarity(vectors)
    # Combinação por versão; na v7 os ajustes foram medidos na validação de treino.
    ranking = 0.3 * similarity + 0.7 * lexical_similarity if bundle.get('version', 1) >= 3 else similarity
    if bundle.get('version', 1) >= 5:
        char_similarity = cosine_similarity(char_vectors)
        ranking = 0.2 * similarity + 0.5 * lexical_similarity + 0.3 * char_similarity
        if bundle.get('version', 1) >= 7:
            tokens = [raw_tokens(a['texto']) for a in articles]
            raw_similarity = np.array([[token_overlap(a, b) for b in tokens] for a in tokens])
            # Palavras novas compartilhadas permitem propor uma candidata, mas o
            # modelo continua sinalizando o vocabulário limitado para revisão.
            recognized_original = recognized.copy()
            shared_context = np.array([[i != j and len(a & b) >= 2
                                        for j, b in enumerate(tokens)] for i, a in enumerate(tokens)])
            recognized |= (char_counts >= 4) & shared_context.any(axis=1)
            ranking = 0.15 * similarity + 0.35 * lexical_similarity + 0.25 * char_similarity + 0.25 * raw_similarity
            if bundle.get('version', 1) >= 8:
                grams = [raw_char_grams(t) for t in tokens]
                raw_char_similarity = np.array([[token_overlap(a, b) for b in grams] for a in grams])
                ranking = (0.15 * similarity + 0.25 * lexical_similarity + 0.20 * char_similarity +
                           0.20 * raw_similarity + 0.20 * raw_char_similarity)
                if bundle.get('version', 1) >= 9:
                    # Textos de comprimentos distintos podem narrar o mesmo fato.
                    containment = np.array([[len(a & b) / min(len(a), len(b))
                                             if a and b else 0.0 for b in tokens] for a in tokens])
                    ranking = 0.85 * ranking + 0.15 * containment
                    if bundle.get('version', 1) >= 10:
                        # Quando o vocabulário aprendido é escasso, usar evidência
                        # textual direta, sem atribuir peso indevido ao vetor neural.
                        limited = np.minimum.outer(word_counts, word_counts) <= 1
                        direct = (0.05 * similarity + 0.10 * lexical_similarity +
                                  0.20 * char_similarity + 0.30 * raw_similarity +
                                  0.35 * raw_char_similarity)
                        ranking = np.where(limited, 0.85 * direct + 0.15 * containment, ranking)
                        if bundle.get('version', 1) >= 11:
                            coverage = np.array([min(1.0, n / max(1, len(t))) for n, t in zip(word_counts, tokens)])
                            reliability = np.minimum.outer(coverage, coverage)
                            # Favorecer evidências independentes do vocabulário quando
                            # a representação aprendida só cobre parte do texto.
                            ranking = reliability * ranking + (1 - reliability) * (0.85 * direct + 0.15 * containment)
                            frequency = Counter(word for token_set in tokens for word in token_set)
                            # Termos raros na coleção valem mais na busca; não
                            # consultar rótulos nem reajustar os modelos treinados.
                            weights = {word: float(np.log((1 + len(tokens)) / (1 + count)) + 1)
                                       for word, count in frequency.items()}
                            weighted = np.zeros_like(raw_similarity)
                            for k, left in enumerate(tokens):
                                for m, right in enumerate(tokens):
                                    union = left | right
                                    if union:
                                        weighted[k, m] = (sum(weights[w] for w in sorted(left & right)) /
                                                          sum(weights[w] for w in sorted(union)))
                            ranking = 0.7 * ranking + 0.3 * weighted
                            if bundle.get('version', 1) >= 12:
                                prefixes = [prefix_tokens(t) for t in tokens]
                                prefix_sim = np.array([[token_overlap(a, b) for b in prefixes] for a in prefixes])
                                names = [name_tokens(a['texto']) for a in articles]
                                name_sim = np.array([[token_overlap(a, b) for b in names] for a in names])
                                ranking = 0.8 * ranking + 0.12 * prefix_sim + 0.08 * name_sim
                                if bundle.get('version', 1) >= 13:
                                    prefix_cover = np.array([[len(a & b) / max(1, min(len(a), len(b)))
                                                              for b in prefixes] for a in prefixes])
                                    name_cover = np.array([[len(a & b) / max(1, min(len(a), len(b)))
                                                            for b in names] for a in names])
                                    ranking = .92 * ranking + .06 * prefix_cover + .02 * name_cover
        if bundle.get('version', 1) >= 6:
            years = [set(re.findall(r'\b(?:19|20)\d{2}\b', a['texto'])) for a in articles]
            for i, year_i in enumerate(years):
                for j, year_j in enumerate(years):
                    if year_i and year_j and year_i.isdisjoint(year_j):
                        ranking[i, j] *= 0.5 if bundle.get('version', 1) >= 7 else 0.8
    records = []
    pending_features, pending_indices = [], []
    for i, article in enumerate(articles):
        if not recognized[i]:
            records.append({'origem': article['id'], 'candidata': None,
                            'semelhanca_exploradora': None, 'pontuacao_verificadora': None,
                            'situacao': 'vocabulário insuficiente; revisão humana necessária'})
            continue
        candidates = sorted((j for j in range(len(articles)) if j != i and recognized[j] and
                             (bundle.get('version', 1) < 7 or
                              (recognized_original[i] and recognized_original[j]) or shared_context[i, j])),
                            key=lambda j: (-ranking[i, j], articles[j]['id']))[:top_k]
        if not candidates:
            records.append({'origem': article['id'], 'candidata': None,
                            'semelhanca_exploradora': None, 'pontuacao_verificadora': None,
                            'situacao': 'sem candidata com vocabulário reconhecido'})
        for j in candidates:
            verifier = bundle['verifier']
            if bundle.get('version', 1) >= 8:
                features = compact_pair_features(embeddings[i], embeddings[j], dense_vectors[i], dense_vectors[j],
                                                 articles[i]['texto'], articles[j]['texto'], char_similarity[i, j],
                                                 version=bundle.get('version', 1))
            elif bundle.get('version', 1) >= 7:
                features = pair_features(embeddings[i], embeddings[j], dense_vectors[i], dense_vectors[j],
                                         articles[i]['texto'], articles[j]['texto'], char_similarity[i, j], raw_similarity[i, j])
            elif bundle.get('version', 1) >= 5:
                features = pair_features(embeddings[i], embeddings[j], dense_vectors[i], dense_vectors[j],
                                         articles[i]['texto'], articles[j]['texto'], char_similarity[i, j])
            elif bundle.get('version', 1) >= 3:
                features = pair_features(embeddings[i], embeddings[j], dense_vectors[i], dense_vectors[j],
                                         articles[i]['texto'], articles[j]['texto'])
            elif bundle.get('version', 1) >= 2:
                features = pair_features(embeddings[i], embeddings[j], dense_vectors[i], dense_vectors[j])
            else:
                features = pair_features(embeddings[i], embeddings[j])
            has_year_conflict = bundle.get('version', 1) >= 6 and bool(years[i] and years[j] and years[i].isdisjoint(years[j]))
            records.append({'origem': article['id'], 'candidata': articles[j]['id'],
                            'semelhanca_exploradora': round(float(similarity[i, j]), 4),
                            'pontuacao_busca': round(float(ranking[i, j]), 4),
                            'pontuacao_verificadora': None,
                            'aviso': '; '.join(filter(None, [
                                'anos distintos; verificar o contexto' if has_year_conflict else None,
                                'vocabulário limitado; sugestão apoiada por palavras compartilhadas'
                                if bundle.get('version', 1) >= 7 and not (recognized_original[i] and recognized_original[j]) else None
                            ])) or None,
                            'situacao': 'revisão humana necessária'})
            if verifier is not None:
                pending_features.append(features)
                pending_indices.append(len(records) - 1)
    # Avaliar os pares de uma vez evita uma chamada do classificador por comparação.
    if pending_features:
        scores = bundle['verifier'].predict_proba(np.asarray(pending_features))[:, 1]
        for index, score in zip(pending_indices, scores):
            records[index]['pontuacao_verificadora'] = round(float(score), 4)
    if bundle.get('version', 1) >= 9:
        for record in records:
            record['prioridade_verificadora'] = verification_priority(record['pontuacao_verificadora'])
    return records


def main():
    parser = argparse.ArgumentParser(description='Protótipo local de redes neurais do PRISMA')
    sub = parser.add_subparsers(dest='command', required=True)
    t = sub.add_parser('treinar')
    t.add_argument('--noticias', required=True)
    t.add_argument('--pares', help='JSON com exemplos revisados; opcional')
    t.add_argument('--modelo', required=True)
    s = sub.add_parser('sugerir')
    s.add_argument('--noticias', required=True)
    s.add_argument('--modelo', required=True)
    s.add_argument('--saida', required=True)
    s.add_argument('--limite', type=int, default=3)
    args = parser.parse_args()
    try:
        articles = load_articles(args.noticias)
        if args.command == 'treinar':
            pairs = json.loads(Path(args.pares).read_text(encoding='utf-8')) if args.pares else []
            if not isinstance(pairs, list):
                raise ValueError('Pares devem ser uma lista JSON.')
            model = train(articles, pairs)
            joblib.dump(model, args.modelo)
            print('Modelo salvo. Verificadora: ' + ('treinada' if model['verifier'] else 'não treinada'))
        else:
            if args.limite < 1:
                raise ValueError('O limite deve ser positivo.')
            # joblib usa pickle: nunca carregar modelos vindos de fontes não confiáveis.
            model = joblib.load(args.modelo)
            result = suggest(model, articles, args.limite)
            Path(args.saida).write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            print(f'{len(result)} sugestões salvas em {args.saida}.')
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(f'Erro: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
