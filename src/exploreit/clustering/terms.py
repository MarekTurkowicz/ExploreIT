"""Terms of a document: its meaningful words in reading order, repetitions included.

Repetitions matter here, unlike in the word cascade: a term used five times says more
about a page than a term used once, and TF-IDF counts them.
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from exploreit.compare import KEYWORD_SPLIT, Database
from exploreit.models import PageContent
from exploreit.ranking.words import STOPWORDS, WORD

TEMPLATE_SHARE = 0.8


def database_contents(database: Database) -> list[PageContent]:
    """Pages of a CSV content database; columns it does not have are left empty."""
    return [
        PageContent(
            url=record["url"],
            title=record.get("title", ""),
            description=record.get("description", ""),
            keywords=[
                keyword.strip()
                for keyword in record.get("keywords", "").split(KEYWORD_SPLIT)
                if keyword.strip()
            ],
            body=record.get("body", ""),
        )
        for record in database.records
        if record.get("url")
    ]


def terms(text: str) -> list[str]:
    """Meaningful words of a text in lower case, in reading order, with repetitions."""
    return [word for word in WORD.findall(text.lower()) if word not in STOPWORDS]


def page_text(content: PageContent) -> str:
    """All text of a page: title, description, keywords and body."""
    return " ".join([content.title, content.description, *content.keywords, content.body])


def select_documents(
    contents: Sequence[PageContent], count: int = 20, min_terms: int = 6
) -> list[PageContent]:
    """The first `count` pages that have at least `min_terms` terms."""
    if count < 1:
        raise ValueError("at least one document is needed")
    chosen = []
    for content in contents:
        if len(terms(page_text(content))) >= min_terms:
            chosen.append(content)
            if len(chosen) == count:
                break
    return chosen


def document_terms(
    documents: Mapping[str, list[str]],
    template_share: float = TEMPLATE_SHARE,
    min_documents: int = 2,
) -> dict[str, list[str]]:
    """Drop terms found in more than `template_share` of documents or in fewer than
    `min_documents`; keep repetitions of the remaining ones.

    Terms on nearly every page come from menus and footers and make all pages look
    alike; terms on a single page cannot link it to any other.
    """
    on_documents = Counter(term for words in documents.values() for term in set(words))
    most = template_share * len(documents)
    kept = {term for term, count in on_documents.items() if min_documents <= count <= most}
    return {url: [term for term in words if term in kept] for url, words in documents.items()}


def collect_documents(
    contents: Sequence[PageContent],
    count: int = 20,
    min_terms: int = 6,
    template_share: float = TEMPLATE_SHARE,
    min_documents: int = 2,
) -> dict[str, list[str]]:
    """Terms of up to `count` pages, without template and one-page terms.

    Pages left with no terms after filtering are dropped.
    """
    chosen = select_documents(contents, count, min_terms)
    documents = {content.url: terms(page_text(content)) for content in chosen}
    filtered = document_terms(documents, template_share, min_documents)
    return {url: words for url, words in filtered.items() if words}


@dataclass(frozen=True)
class TermSummary:
    documents: int
    terms: int
    distinct: int
    shared: int


def summarize_terms(documents: Mapping[str, Sequence[str]]) -> TermSummary:
    """How many documents and terms a database has; `shared` terms are in two or more."""
    on_documents = Counter(term for words in documents.values() for term in set(words))
    return TermSummary(
        documents=len(documents),
        terms=sum(len(words) for words in documents.values()),
        distinct=len(on_documents),
        shared=sum(count >= 2 for count in on_documents.values()),
    )
