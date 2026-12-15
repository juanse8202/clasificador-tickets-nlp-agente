import joblib
import numpy as np
from sklearn.base import clone
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from src.nlp.features import HybridTfidfVectorizer, feature_trace


def test_hybrid_fits_training_only_and_roundtrips(tmp_path):
    texts = ['pedido enviado paquete', 'pedido entrega paquete',
             'factura pago tarjeta', 'factura cobro tarjeta']
    labels = ['Logística', 'Logística', 'Finanzas', 'Finanzas']
    model = Pipeline([('tfidf', HybridTfidfVectorizer(char_min_df=1)),
                      ('classifier', LogisticRegression(random_state=42))]).fit(texts, labels)
    v = model.named_steps['tfidf']
    vocabulary = dict(v.vocabulary_)
    probe = ['pedido enviado', 'factura pago']
    expected = model.predict_proba(probe)
    path = tmp_path / 'hybrid.joblib'
    joblib.dump(model, path)
    restored = joblib.load(path)
    np.testing.assert_allclose(restored.predict_proba(probe), expected)
    assert any(term.startswith('char:') for term in vocabulary)
    assert any(term.startswith('word:') for term in vocabulary)
    assert v.vocabulary_ == vocabulary
    assert not hasattr(clone(v), 'vocabulary_')
    assert feature_trace(v, 'pedido enviado')['feature_extraction']['representation'] == 'word_char'


def test_incidental_character_matches_do_not_classify_unknown_words():
    v = HybridTfidfVectorizer(char_min_df=1).fit(['pedido paquete', 'pago factura'])
    # "pedixxx" comparte fragmentos con pedido, pero ninguna raíz completa conocida.
    assert v.word_.transform(['pedixxx']).nnz == 0
    assert v.char_.transform(['pedixxx']).nnz > 0
    assert v.transform(['pedixxx']).nnz == 0
    assert v.transform(['pedido']).nnz > 0
