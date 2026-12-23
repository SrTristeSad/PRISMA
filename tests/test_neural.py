import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'neural'))
from prisma_neural import load_articles, suggest, train, pair_features, raw_word_overlap, compact_pair_features, encode, verification_priority
import numpy as np
from dados_treino import training_data
from itertools import combinations


class NeuralTests(unittest.TestCase):
    def setUp(self):
        self.articles = load_articles(ROOT / 'neural/exemplo_noticias.json')
        self.pairs = json.loads((ROOT / 'neural/exemplo_pares.json').read_text())

    def test_both_networks_and_untrained_verifier(self):
        model = train(self.articles, self.pairs)
        self.assertEqual(model['explorer'].hidden_layer_sizes, (50,))
        self.assertEqual(model['verifier'].hidden_layer_sizes, (50,))
        self.assertEqual(model['version'], 13)
        self.assertIn('char_vectorizer', model)
        self.assertEqual(model['verifier'].n_features_in_, 19)
        result = suggest(model, self.articles, 1)
        self.assertEqual(len(result), 4)
        self.assertTrue(all(0 <= row['pontuacao_verificadora'] <= 1 for row in result))
        self.assertTrue(all(row['prioridade_verificadora'] == verification_priority(row['pontuacao_verificadora'])
                            for row in result))
        no_verifier = train(self.articles, [])
        self.assertIsNone(suggest(no_verifier, self.articles, 1)[0]['pontuacao_verificadora'])

    def test_verifier_runs_in_batch_and_warns_about_different_years(self):
        model = train(self.articles, self.pairs)
        articles = [dict(self.articles[0], texto=self.articles[0]['texto'] + ' 2019'),
                    dict(self.articles[1], texto=self.articles[1]['texto'] + ' 2020'),
                    self.articles[2]]
        with patch.object(model['verifier'], 'predict_proba', wraps=model['verifier'].predict_proba) as predict:
            result = suggest(model, articles, 2)
            self.assertEqual(predict.call_count, 1)
        conflicting = next(r for r in result if r['origem'] == articles[0]['id'] and r['candidata'] == articles[1]['id'])
        self.assertIn('anos distintos', conflicting['aviso'])
        self.assertIsNotNone(conflicting['pontuacao_verificadora'])

    def test_rejects_invalid_labels_and_pairs(self):
        with self.assertRaises(ValueError):
            train(self.articles, [{'a': 'demo-1', 'b': 'demo-2', 'relacionadas': 'sim'}])
        with self.assertRaises(ValueError):
            train(self.articles, [self.pairs[0], self.pairs[0]])

    def test_cli_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            model, output = Path(tmp) / 'model.joblib', Path(tmp) / 'output.json'
            base = [sys.executable, str(ROOT / 'neural/prisma_neural.py')]
            subprocess.run(base + ['treinar', '--noticias', str(ROOT / 'neural/exemplo_noticias.json'), '--pares', str(ROOT / 'neural/exemplo_pares.json'), '--modelo', str(model)], check=True, capture_output=True)
            subprocess.run(base + ['sugerir', '--noticias', str(ROOT / 'neural/exemplo_noticias.json'), '--modelo', str(model), '--saida', str(output), '--limite', '1'], check=True, capture_output=True)
            self.assertEqual(len(json.loads(output.read_text())), 4)


class VocabularyTests(unittest.TestCase):
    def test_unknown_vocabulary_is_not_scored(self):
        articles = load_articles(ROOT / 'neural/exemplo_noticias.json')
        model = train(articles, [])
        result = suggest(model, [{'id':'a','texto':'xilofone quasar'}, {'id':'b','texto':'lagartixa plutonio'}], 1)
        self.assertTrue(all(row['candidata'] is None and row['semelhanca_exploradora'] is None for row in result))

    def test_one_recognized_word_does_not_create_a_match(self):
        articles = load_articles(ROOT / 'neural/exemplo_noticias.json')
        model = train(articles, [])
        result = suggest(model, [{'id': 'a', 'texto': 'hospital quasar desconhecido'},
                                 {'id': 'b', 'texto': 'hospital' }], 1)
        self.assertTrue(all(row['candidata'] is None for row in result))

    def test_raw_word_overlap_normalizes_accents_and_unknown_words(self):
        self.assertEqual(raw_word_overlap('São prevenção', 'sao prevencao'), 1.0)
        self.assertEqual(raw_word_overlap('xilofone', 'plutônio'), 0.0)
        self.assertEqual(raw_word_overlap('de um', 'de um'), 0.0)
        self.assertEqual(raw_word_overlap('hospital quasar', 'hospital quasar leitos'), 2 / 3)

    def test_shared_novel_words_allow_a_warned_suggestion(self):
        articles = load_articles(ROOT / 'neural/exemplo_noticias.json')
        model = train(articles, [])
        query = [{'id': 'a', 'texto': 'hospital quasar nebulosa'},
                 {'id': 'b', 'texto': 'quasar nebulosa hospitalar'},
                 {'id': 'c', 'texto': 'safra arroz alimentos'}]
        result = suggest(model, query, 2)
        row = next(r for r in result if r['origem'] == 'b')
        self.assertEqual(row['candidata'], 'a')
        self.assertIn('vocabulário limitado', row['aviso'])
        self.assertIsNone(row['pontuacao_verificadora'])

    def test_compact_features_are_finite_and_symmetric(self):
        a, b = np.array([0.1, -0.3]), np.array([0.4, 0.2])
        x, y = np.array([1., 0., 0.]), np.array([0.6, 0.8, 0.])
        left, right = 'prevenção 2019', 'prevencao 2020'
        f = compact_pair_features(a, b, x, y, left, right, .3)
        self.assertEqual(f.shape, (10,))
        np.testing.assert_allclose(f, compact_pair_features(b, a, y, x, right, left, .3))
        self.assertEqual(f[4], 1.0)
        z = np.zeros(2)
        empty = compact_pair_features(z, z, z, z, 'de um', 'de um', 0)
        np.testing.assert_array_equal(empty, np.zeros(10))

    def test_v12_features_preserve_symmetry_and_coverage(self):
        z = np.zeros(2)
        a, b = 'Clube Flamengo conquista título', 'Time Flamengo campeão'
        f = compact_pair_features(z, z, z, z, a, b, 0.0, version=12)
        self.assertEqual(f.shape, (14,))
        self.assertTrue(np.isfinite(f).all())
        np.testing.assert_array_equal(f, compact_pair_features(z, z, z, z, b, a, 0.0, version=12))
        self.assertEqual(f[11], 1.0)
        self.assertEqual(f[12], 0.0)
        self.assertEqual(f[13], 0.0)

    def test_v13_features_are_symmetric_and_reward_shared_anchors(self):
        z = np.zeros(2)
        a, b = 'Clube Flamengo conquista título', 'Time Flamengo campeão'
        f = compact_pair_features(z, z, z, z, a, b, 0., version=13)
        self.assertEqual(f.shape, (19,))
        self.assertTrue(np.isfinite(f).all())
        np.testing.assert_allclose(f, compact_pair_features(z, z, z, z, b, a, 0., version=13))
        self.assertGreater(f[16], 0.)
        self.assertEqual(f[17], 1.)

    def test_fresh_sample_is_disjoint_from_previous_and_training(self):
        original = load_articles(ROOT / 'neural/amostra_real.json')
        independent = load_articles(ROOT / 'neural/amostra_independente.json')
        expanded = training_data(ROOT / 'neural/amostra_treino_ampliado.json')
        fresh = load_articles(ROOT / 'neural/amostra_independente_v12.json')
        for key in ('id', 'evento', 'fonte'):
            self.assertFalse({a[key] for a in original + independent + expanded} & {a[key] for a in fresh})
        self.assertEqual(len(fresh), 14)
        self.assertEqual(len({a['evento'] for a in fresh}), 7)
        with self.assertRaises(ValueError):
            training_data(ROOT / 'neural/amostra_independente_v12.json')

    def test_same_year_is_not_content_match_in_v9(self):
        z = np.zeros(2)
        f8 = compact_pair_features(z, z, z, z, 'hospital 2020', 'enchente 2020', 0, version=8)
        f9 = compact_pair_features(z, z, z, z, 'hospital 2020', 'enchente 2020', 0, version=9)
        self.assertEqual(f8[3], 1.0)
        self.assertEqual(f9[3], 0.0)
        self.assertEqual(f9[4], 0.0)
        np.testing.assert_array_equal(f9, compact_pair_features(z, z, z, z, 'enchente 2020', 'hospital 2020', 0, version=9))

    def test_verification_priority_is_conservative(self):
        self.assertIsNone(verification_priority(None))
        self.assertEqual(verification_priority(.49), 'sugestão fraca')
        self.assertEqual(verification_priority(.50), 'inconclusiva')
        self.assertEqual(verification_priority(.6999), 'inconclusiva')
        self.assertEqual(verification_priority(.70), 'sugestão forte')

    def test_empty_vocabulary_has_zero_embedding(self):
        articles = load_articles(ROOT / 'neural/exemplo_noticias.json')
        model = train(articles, [])
        embedding = encode(model, [{'id': 'x', 'texto': 'xilofone quasar'}])
        np.testing.assert_array_equal(embedding, np.zeros((1, 50)))

    def test_pair_features_are_symmetric(self):
        a, b = np.array([0.1, 0.3]), np.array([0.4, 0.2])
        x, y = np.array([1., 0., 0.]), np.array([0.6, 0.8, 0.])
        np.testing.assert_allclose(pair_features(a, b, x, y), pair_features(b, a, y, x))
        np.testing.assert_allclose(pair_features(a, b, x, y, 'evento 2019', 'evento 2013'),
                                   pair_features(b, a, y, x, 'evento 2013', 'evento 2019'))
        self.assertEqual(pair_features(a, b, x, y, 'evento 2019', 'evento 2013')[-1], 1.0)
        self.assertEqual(pair_features(a, b, x, y, 'evento 2019', 'data ausente')[-1], 0.0)
        np.testing.assert_allclose(pair_features(a, b, x, y, 'evento 2019', 'evento 2013', .3),
                                   pair_features(b, a, y, x, 'evento 2013', 'evento 2019', .3))

        np.testing.assert_allclose(pair_features(a, b, x, y, 'evento 2019', 'evento 2013', .3, .2),
                                   pair_features(b, a, y, x, 'evento 2013', 'evento 2019', .3, .2))

    def test_extended_training_is_disjoint_from_both_test_sets(self):
        training = training_data(ROOT / 'neural/amostra_treino_ampliado.json')
        self.assertEqual(len(training), 142)
        self.assertEqual(len({a['evento'] for a in training}), 71)
        with self.assertRaises(ValueError):
            training_data(ROOT / 'neural/amostra_independente.json')

    def test_verifier_learns_from_held_out_events(self):
        training = training_data()[:12]
        pairs = [{'a': a['id'], 'b': b['id'], 'relacionadas': a['evento'] == b['evento']}
                 for a, b in combinations(training, 2)]
        model = train(training, pairs, max_features=128)
        self.assertEqual(model['verifier_training'], 'acontecimentos separados')
        self.assertEqual(model['verifier_training_positive'], 2 * sum(p['relacionadas'] for p in pairs))
        self.assertLess(model['verifier_training_pairs'], len(pairs))
        self.assertEqual(model['verifier'].hidden_layer_sizes, (50,))

    def test_independent_sample_does_not_overlap_original(self):
        original = json.loads((ROOT / 'neural/amostra_real.json').read_text(encoding='utf-8'))
        independent = load_articles(ROOT / 'neural/amostra_independente.json')
        self.assertFalse({a['evento'] for a in original} & {a['evento'] for a in independent})
        self.assertFalse({a['id'] for a in original} & {a['id'] for a in independent})
        self.assertTrue(all(a['divisao'] == 'teste' and a['fonte'].startswith('https://') for a in independent))
        self.assertEqual(len(independent), 20)
        self.assertEqual(len({a['evento'] for a in independent}), 10)

    def test_real_events_do_not_leak_between_splits(self):
        data = json.loads((ROOT / 'neural/amostra_real.json').read_text(encoding='utf-8'))
        train_events = {a['evento'] for a in data if a['divisao'] == 'treino'}
        test_events = {a['evento'] for a in data if a['divisao'] == 'teste'}
        self.assertFalse(train_events & test_events)
        self.assertTrue(all(a.get('fonte', '').startswith('https://') for a in data))


if __name__ == '__main__':
    unittest.main()
