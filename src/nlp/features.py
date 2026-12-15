"""TF-IDF de palabras y fragmentos de caracteres en un único transformador.

Ambas ramas se ajustan solo con entrenamiento. Los fragmentos ayudan con
variaciones y errores ortográficos sin asignar áreas mediante palabras clave.
"""
from __future__ import annotations

import numpy as np
from scipy.sparse import hstack
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize as normalize_features
from sklearn.utils.validation import check_is_fitted

from src.nlp.preprocessing import SpanishTokenizer, normalize


class HybridTfidfVectorizer(TransformerMixin, BaseEstimator):
    def __init__(self, method='stemming', ngram_range=(1, 2), char_range=(3, 5),
                 char_weight=1.0, min_df=1, char_min_df=2):
        self.method = method
        self.ngram_range = ngram_range
        self.char_range = char_range
        self.char_weight = char_weight
        self.min_df = min_df
        self.char_min_df = char_min_df
        self.tokenizer = SpanishTokenizer(method)

    def fit(self, raw_documents, y=None):
        texts = list(raw_documents)
        self.tokenizer = SpanishTokenizer(self.method)
        self.word_ = TfidfVectorizer(tokenizer=self.tokenizer, token_pattern=None,
                                    lowercase=False, ngram_range=self.ngram_range,
                                    min_df=self.min_df, sublinear_tf=True).fit(texts)
        self.char_ = TfidfVectorizer(analyzer='char_wb', preprocessor=normalize,
                                    lowercase=False, ngram_range=self.char_range,
                                    min_df=self.char_min_df, sublinear_tf=True).fit(texts)
        self.vocabulary_ = {str(term): i for i, term in enumerate(self.get_feature_names_out())}
        self.idf_ = np.concatenate([self.word_.idf_, self.char_.idf_])
        return self

    def transform(self, raw_documents):
        check_is_fitted(self, ['word_', 'char_'])
        texts = list(raw_documents)
        words = self.word_.transform(texts)
        chars = self.char_.transform(texts) * self.char_weight
        # Fragmentos coincidentes por azar no bastan para clasificar texto sin
        # ninguna palabra/raíz conocida. El agente pedirá una aclaración.
        chars = chars.multiply(np.asarray(words.getnnz(axis=1) > 0)[:, None])
        features = hstack([words, chars], format='csr')
        features.eliminate_zeros()
        return normalize_features(features, norm='l2', copy=False)

    def get_feature_names_out(self, input_features=None):
        check_is_fitted(self, ['word_', 'char_'])
        return np.asarray([f'word:{term}' for term in self.word_.get_feature_names_out()]
                          + [f'char:{term}' for term in self.char_.get_feature_names_out()], dtype=object)

    def trace(self, text):
        trace = self.tokenizer.trace(text)
        trace['feature_extraction'] = {
            'representation': 'word_char', 'word_ngrams': list(self.ngram_range),
            'char_ngrams': list(self.char_range), 'char_weight': self.char_weight,
            'char_preprocessing': 'normalize; caracteres dentro de palabras, sin stemming',
        }
        return trace


def feature_trace(vectorizer, text):
    """Traza de la representación realmente utilizada, incluidos pipelines anteriores."""
    if callable(getattr(vectorizer, 'trace', None)):
        return vectorizer.trace(text)
    return vectorizer.tokenizer.trace(text)
