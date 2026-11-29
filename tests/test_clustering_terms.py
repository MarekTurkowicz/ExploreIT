from pathlib import Path

import pytest

from exploreit.clustering.terms import (
    TermSummary,
    collect_documents,
    database_contents,
    document_terms,
    page_text,
    select_documents,
    summarize_terms,
    terms,
)
from exploreit.compare import load_database
from exploreit.models import PageContent


def test_terms_keep_repetitions_and_skip_short_words_numbers_and_stopwords() -> None:
    assert terms("Kot i KOT, pies 123 kot and the") == ["kot", "kot", "pies", "kot"]


def test_terms_of_empty_text() -> None:
    assert terms("") == []


def test_page_text_joins_all_fields() -> None:
    content = PageContent(
        url="u", title="Title", description="Desc", keywords=["one", "two"], body="Body"
    )

    assert page_text(content) == "Title Desc one two Body"


def test_select_documents_skips_pages_with_too_few_terms() -> None:
    rich = PageContent(url="rich", body="alpha beta gamma delta epsilon zeta")
    poor = PageContent(url="poor", body="alpha beta gamma")

    assert select_documents([poor, rich], min_terms=6) == [rich]


def test_select_documents_stops_at_count() -> None:
    pages = [PageContent(url=f"p{i}", body="alpha beta gamma") for i in range(5)]

    assert [page.url for page in select_documents(pages, count=2, min_terms=3)] == ["p0", "p1"]


def test_select_documents_needs_a_positive_count() -> None:
    with pytest.raises(ValueError):
        select_documents([], count=0)


def test_template_terms_are_dropped() -> None:
    documents = {"a": ["menu", "kot"], "b": ["menu", "kot"], "c": ["menu", "ryba"]}

    kept = document_terms(documents, template_share=0.8, min_documents=1)

    assert all("menu" not in words for words in kept.values())


def test_rare_terms_are_dropped_and_repetitions_kept() -> None:
    documents = {"a": ["kot", "kot", "pies"], "b": ["kot", "ryba"], "c": ["ryba"]}

    kept = document_terms(documents, template_share=1.0, min_documents=2)

    assert kept == {"a": ["kot", "kot"], "b": ["kot", "ryba"], "c": ["ryba"]}


def test_collect_documents_drops_pages_left_without_terms() -> None:
    contents = [
        PageContent(url="a", body="kot kot pies ryba alpha beta"),
        PageContent(url="b", body="kot ryba gamma delta epsilon zeta"),
        PageContent(url="c", body="omega theta iota kappa lambda sigma"),
    ]

    documents = collect_documents(contents, min_terms=6, template_share=1.0, min_documents=2)

    assert documents == {"a": ["kot", "kot", "ryba"], "b": ["kot", "ryba"]}


def test_summarize_terms() -> None:
    summary = summarize_terms({"a": ["kot", "kot", "pies"], "b": ["kot", "ryba"]})

    assert summary == TermSummary(documents=2, terms=5, distinct=3, shared=1)


def test_database_contents_reads_text_columns(tmp_path: Path) -> None:
    path = tmp_path / "pages.csv"
    path.write_text("url;title;keywords\na;Kot;web, crawler\n;no url;\n", encoding="utf-8")

    contents = database_contents(load_database(path))

    assert contents == [PageContent(url="a", title="Kot", keywords=["web", "crawler"])]
