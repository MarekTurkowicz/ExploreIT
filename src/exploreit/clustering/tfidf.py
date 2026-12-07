"""Documents as vectors of term weights, as Weka's StringToWordVector filter makes them.

The options follow Weka's names:
- `output_word_counts`: a term's value is how many times the document uses it
  (otherwise 1 if it uses it at all, 0 if not);
- `tf_transform`: the value f becomes log(1 + f);
- `idf_transform`: the value f becomes f * log(N / df), where N is the number of
  documents and df the number of documents with the term;
- `words_to_keep`: only the most frequent terms are kept (by all their uses together);
  terms tied with the last one kept stay as well;
- `normalize_doc_length`: every document's weights are scaled to the average
  Euclidean length of all documents (Weka's "Normalize all data").

Terms become columns in alphabetical order, like Weka's dictionary.
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from exploreit.clustering.arff import NUMERIC, STRING, Attribute, Value

WORDS_TO_KEEP = 1000


@dataclass(frozen=True)
class TermMatrix:
    """Documents (rows) by terms (columns)."""

    urls: tuple[str, ...]
    terms: tuple[str, ...]
    values: np.ndarray


def kept_terms(documents: Mapping[str, Sequence[str]], words_to_keep: int | None) -> list[str]:
    """Terms of all documents in alphabetical order, the `words_to_keep` most used ones."""
    uses = Counter(term for words in documents.values() for term in words)
    if words_to_keep is not None and len(uses) > words_to_keep:
        if words_to_keep < 1:
            raise ValueError("words_to_keep must be at least 1")
        least = sorted(uses.values(), reverse=True)[words_to_keep - 1]
        uses = Counter({term: count for term, count in uses.items() if count >= least})
    return sorted(uses)


def word_counts(
    documents: Mapping[str, Sequence[str]], words_to_keep: int | None = WORDS_TO_KEEP
) -> TermMatrix:
    """How many times each document uses each kept term."""
    terms = kept_terms(documents, words_to_keep)
    column = {term: index for index, term in enumerate(terms)}
    values = np.zeros((len(documents), len(terms)))
    for row, words in enumerate(documents.values()):
        for term in words:
            if term in column:
                values[row, column[term]] += 1
    return TermMatrix(tuple(documents), tuple(terms), values)


def string_to_word_vector(
    documents: Mapping[str, Sequence[str]],
    *,
    output_word_counts: bool = True,
    tf_transform: bool = True,
    idf_transform: bool = True,
    words_to_keep: int | None = WORDS_TO_KEEP,
    normalize_doc_length: bool = False,
) -> TermMatrix:
    """Term weights of every document; with the defaults these are TF-IDF weights."""
    counts = word_counts(documents, words_to_keep)
    values = counts.values if output_word_counts else (counts.values > 0).astype(float)
    if tf_transform:
        values = np.log1p(values)
    if idf_transform:
        with_term = np.count_nonzero(counts.values, axis=0)
        values = values * np.log(len(counts.urls) / np.maximum(with_term, 1))
    if normalize_doc_length:
        values = normalized_lengths(values)
    return TermMatrix(counts.urls, counts.terms, values)


def normalized_lengths(values: np.ndarray) -> np.ndarray:
    """Every row scaled to the average Euclidean length of all rows.

    Weka's normalizeDocLength: a long page no longer lies far from every other page
    just because it uses many words. Rows of zeros stay zeros.
    """
    lengths = np.linalg.norm(values, axis=1, keepdims=True)
    if len(values) == 0:
        return values
    scaled: np.ndarray = np.divide(
        values * lengths.mean(), lengths, out=np.zeros_like(values), where=lengths > 0
    )
    return scaled


def matrix_attributes(matrix: TermMatrix) -> list[Attribute]:
    """The URL column followed by one numeric column per term.

    The URL column is renamed when "url" is also a term, since names must be unique.
    """
    url = "url_" if "url" in matrix.terms else "url"
    return [(url, STRING), *((term, NUMERIC) for term in matrix.terms)]


def matrix_rows(matrix: TermMatrix) -> list[list[Value]]:
    return [
        [url, *(float(value) for value in row)]
        for url, row in zip(matrix.urls, matrix.values, strict=True)
    ]
