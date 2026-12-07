"""Command-line interface."""

import webbrowser
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer
from pydantic import ValidationError
from rich.console import Console
from rich.markup import escape
from rich.table import Table

from exploreit import __version__
from exploreit.compare import comparison_rows, load_database
from exploreit.config import CrawlConfig, parse_headers
from exploreit.crawler import CrawlResult, crawl
from exploreit.experiments import (
    CHART_FILE,
    PARAMETERS,
    SUMMARY_COLUMNS,
    SUMMARY_FILE,
    experiment_configs,
    experiment_name,
    load_results,
    run_experiments,
    save_comparison,
)
from exploreit.export import write_gexf, write_html
from exploreit.frontier import Strategy
from exploreit.graph import compute_stats
from exploreit.models import CrawledPage
from exploreit.options import (
    USER_AGENT,
    ContentField,
    Dangling,
    Distance,
    LinkMode,
    Normalization,
)
from exploreit.storage import write_csv, write_sqlite
from exploreit.urls import Scope

if TYPE_CHECKING:
    from exploreit.clustering.tfidf import TermMatrix

app = typer.Typer(help="ExploreIT: web structure exploration toolkit.", no_args_is_help=True)
console = Console()

MaxDepth = Annotated[int, typer.Option(help="Deepest level to visit (0 = start page only).")]
MaxPages = Annotated[int, typer.Option(help="Stop a crawl after this many pages.")]
Delay = Annotated[float, typer.Option(help="Seconds between requests to the same host.")]
IgnoreRobots = Annotated[bool, typer.Option("--ignore-robots", help="Do not check robots.txt.")]
UserAgent = Annotated[str, typer.Option(help="User-Agent sent with every request.")]
Headers = Annotated[
    list[str],
    typer.Option(
        "--header",
        default_factory=list,
        help="Extra request header 'Name: value'. Repeat for more. "
        "This does not get past anti-bot services such as DataDome or Cloudflare.",
    ),
]
CrawlFile = Annotated[
    Path, typer.Argument(exists=True, dir_okay=False, help="A crawl result (JSON).")
]


@app.callback()
def main() -> None:
    """Crawl websites, analyse their link graph and store page content."""


@app.command()
def version() -> None:
    """Show the application version."""
    typer.echo(f"exploreit {__version__}")


@app.command()
def ui(
    data_dir: Annotated[Path, typer.Option("--data", help="Where crawl results are saved.")] = Path(
        "data"
    ),
) -> None:
    """Open the desktop application."""
    from exploreit.gui.app import run_app

    run_app(data_dir)


@app.command("crawl")
def crawl_command(
    start_url: Annotated[str, typer.Argument(help="URL to start crawling from.")],
    header: Headers,
    strategy: Annotated[Strategy, typer.Option(help="Order of visiting pages.")] = Strategy.BFS,
    scope: Annotated[Scope, typer.Option(help="How far from the start URL to go.")] = Scope.SERVER,
    links: Annotated[LinkMode, typer.Option(help="Which links to follow.")] = LinkMode.HYPERLINKS,
    max_depth: MaxDepth = 3,
    max_pages: MaxPages = 100,
    delay: Delay = 1.0,
    ignore_robots: IgnoreRobots = False,
    user_agent: UserAgent = USER_AGENT,
    content: Annotated[
        bool, typer.Option("--content", help="Also keep title, meta tags and body text.")
    ] = False,
    output: Annotated[
        Path, typer.Option("--output", "-o", help="Where to save the result.")
    ] = Path("data/crawl.json"),
) -> None:
    """Crawl a website and save its link graph (and optionally page content) as JSON."""
    config = _validated(
        lambda: CrawlConfig(
            start_url=start_url,
            strategy=strategy,
            scope=scope,
            link_mode=links,
            max_depth=max_depth,
            max_pages=max_pages,
            delay=delay,
            respect_robots=not ignore_robots,
            store_content=content,
            user_agent=user_agent,
            headers=_headers(header),
        )
    )
    result = crawl(config, on_page=_print_page)
    for url, reason in result.failed.items():
        console.print(f"[red]failed[/] {escape(url)}: {escape(reason)}", soft_wrap=True)
    result.save(output)
    console.print(_stats_table(result))
    console.print(f"Saved to {output}")


@app.command()
def stats(crawl_file: CrawlFile = Path("data/crawl.json")) -> None:
    """Show the structure of a crawled link graph."""
    console.print(_stats_table(CrawlResult.load(crawl_file)))


@app.command()
def graph(
    crawl_file: CrawlFile = Path("data/crawl.json"),
    all_links: Annotated[
        bool, typer.Option("--all-links", help="Also show linked pages that were not visited.")
    ] = False,
    gexf: Annotated[bool, typer.Option("--gexf", help="Also save a GEXF file for Gephi.")] = False,
    open_browser: Annotated[
        bool, typer.Option("--open", help="Open the graph in the web browser.")
    ] = False,
) -> None:
    """Draw the link graph as an interactive HTML page next to the crawl file."""
    result = CrawlResult.load(crawl_file)
    html_file = crawl_file.with_suffix(".html")
    write_html(result, html_file, visited_only=not all_links)
    console.print(f"Graph saved to {html_file}")
    if gexf:
        gexf_file = crawl_file.with_suffix(".gexf")
        write_gexf(result, gexf_file)
        console.print(f"GEXF saved to {gexf_file}")
    if open_browser:
        webbrowser.open(html_file.resolve().as_uri())


@app.command()
def plots(crawl_file: CrawlFile = Path("data/crawl.json")) -> None:
    """Save PNG charts of a crawl next to the crawl file."""
    from exploreit.plots import levels_figure, out_links_figure, save_figure

    result = CrawlResult.load(crawl_file)
    for suffix, figure in (("levels", levels_figure), ("out-links", out_links_figure)):
        path = crawl_file.with_name(f"{crawl_file.stem}-{suffix}.png")
        save_figure(figure(result), path)
        console.print(f"Chart saved to {path}")


@app.command()
def experiment(
    start_url: Annotated[str, typer.Argument(help="URL to start every crawl from.")],
    strategies: Annotated[
        list[Strategy],
        typer.Option(
            "--strategy",
            default_factory=lambda: list(Strategy),
            show_default="all",
            help="Strategies to try.",
        ),
    ],
    scopes: Annotated[
        list[Scope],
        typer.Option(
            "--scope",
            default_factory=lambda: list(Scope),
            show_default="all",
            help="Scopes to try.",
        ),
    ],
    link_modes: Annotated[
        list[LinkMode],
        typer.Option(
            "--links",
            default_factory=lambda: list(LinkMode),
            show_default="all",
            help="Link modes to try.",
        ),
    ],
    max_depth: MaxDepth = 3,
    max_pages: MaxPages = 100,
    delay: Delay = 1.0,
    ignore_robots: IgnoreRobots = False,
    output: Annotated[
        Path, typer.Option("--output", "-o", help="Directory for the results.")
    ] = Path("data/experiments"),
) -> None:
    """Crawl a site with every parameter combination and compare the link graphs.

    Each option can be repeated to pick a subset, e.g. --scope server --scope web.
    """
    configs = _validated(
        lambda: experiment_configs(
            start_url,
            strategies,
            scopes,
            link_modes,
            max_depth=max_depth,
            max_pages=max_pages,
            delay=delay,
            respect_robots=not ignore_robots,
        )
    )

    def report(config: CrawlConfig, result: CrawlResult) -> None:
        console.print(
            f"{experiment_name(config)}: {len(result.pages)} pages, {len(result.edges)} links"
        )

    run_experiments(configs, output, on_crawl=report)
    _print_comparison(output)


@app.command()
def rank(
    crawl_file: CrawlFile = Path("data/crawl.json"),
    normalization: Annotated[
        Normalization, typer.Option(help="How prestige is rescaled after every step.")
    ] = Normalization.SUM,
    dangling: Annotated[
        Dangling, typer.Option(help="What happens to the vote of pages without links out.")
    ] = Dangling.LOST,
    smoothing: Annotated[
        float, typer.Option(min=0, max=0.99, help="Part of the old value kept each step.")
    ] = 0.0,
    jump: Annotated[
        float, typer.Option(min=0, max=0.99, help="Chance of jumping to any page (damping).")
    ] = 0.0,
    max_iterations: Annotated[int, typer.Option(min=1, help="Stop after this many steps.")] = 200,
    top: Annotated[int, typer.Option(min=1, help="How many pages to list.")] = 20,
    words: Annotated[
        int, typer.Option(min=1, help="Words in the first round of the word cascade.")
    ] = 10,
    weight_links: Annotated[float, typer.Option(min=0, help="ExploreIT rank: links.")] = 0.5,
    weight_text: Annotated[float, typer.Option(min=0, help="ExploreIT rank: text.")] = 0.3,
    weight_bridges: Annotated[float, typer.Option(min=0, help="ExploreIT rank: bridges.")] = 0.2,
    weight_query: Annotated[
        float, typer.Option(min=0, help="ExploreIT rank: query match (with --query).")
    ] = 0.5,
    query: Annotated[
        str, typer.Option(help="Search words: ExploreIT rank then ranks only matching pages.")
    ] = "",
    keep_duplicates: Annotated[
        bool, typer.Option(help="Keep http/https, www and same-text copies as separate pages.")
    ] = False,
) -> None:
    """Rank the pages of a crawl by their links with every method and compare them.

    Saves the ranking, both adjacency matrices and a page legend as CSV next to the
    crawl file.
    """
    from exploreit.ranking.graph import check_requirements, link_graph, shortest_cycle
    from exploreit.ranking.matrix import (
        adjacency_matrix,
        short_labels,
        write_legend_csv,
        write_matrix_csv,
    )
    from exploreit.ranking.methods import (
        Settings,
        compare,
        format_eigenvalue,
        format_tau,
        write_ranking_csv,
    )

    graph = link_graph(CrawlResult.load(crawl_file), merge_duplicates=not keep_duplicates)
    labels = dict(zip(graph.pages, short_labels(graph), strict=True))
    checks = Table(title="Graph requirements", show_header=False)
    for check in check_requirements(graph):
        checks.add_row(
            "[green]✔[/]" if check.met else "[red]✘[/]", check.description, str(check.actual)
        )
    if cycle := shortest_cycle(graph):
        checks.add_row("", "cycle", " → ".join(labels[page] for page in [*cycle, cycle[0]]))
    if graph.merged:
        checks.add_row("", "duplicate addresses merged", str(len(graph.merged)))
    console.print(checks)
    if not graph.pages:
        raise typer.Exit(code=1)

    settings = Settings(
        normalization=normalization,
        dangling=dangling,
        smoothing=smoothing,
        jump=jump,
        max_iterations=max_iterations,
        cascade_words=words,
        weight_links=weight_links,
        weight_text=weight_text,
        weight_bridges=weight_bridges,
        weight_query=weight_query,
        query=query,
    )
    if not graph.texts:
        console.print("[yellow]No page content in this crawl:[/] the word cascade is empty.")
    comparison = compare(graph, settings)
    methods = Table(title="Methods")
    for column in ("method", "iterations", "settled", "ms", "eigenvalue"):
        methods.add_column(column, justify="left" if column == "method" else "right")
    for result in comparison.results:
        methods.add_row(
            result.method.name,
            str(result.scores.iterations),
            "yes" if result.scores.converged else "[red]no[/]",
            f"{result.seconds * 1000:.1f}",
            format_eigenvalue(result.scores.eigenvalue),
        )
    console.print(methods)

    ranking = Table(title=f"Top {top} pages (place and score per method)")
    ranking.add_column("page")
    ranking.add_column("url", overflow="fold")
    for result in comparison.results:
        ranking.add_column(result.method.name, justify="right")
    for page, page_places, scores in comparison.table()[:top]:
        cells = (f"{p}. {s:.4g}" for p, s in zip(page_places, scores, strict=True))
        ranking.add_row(labels[page], escape(page), *cells)
    console.print(ranking)

    agreement = Table(title="Agreement (Kendall tau: 1 same order, -1 reversed)")
    agreement.add_column("methods")
    agreement.add_column("tau", justify="right")
    for first, second, tau in comparison.agreement():
        agreement.add_row(f"{first} vs {second}", format_tau(tau))
    console.print(agreement)

    stem = crawl_file.with_name(crawl_file.stem)
    write_ranking_csv(comparison, Path(f"{stem}-ranking.csv"))
    write_matrix_csv(adjacency_matrix(graph), list(labels.values()), Path(f"{stem}-A.csv"))
    write_matrix_csv(
        adjacency_matrix(graph, weighted=True),
        list(labels.values()),
        Path(f"{stem}-A-weighted.csv"),
    )
    write_legend_csv(graph, Path(f"{stem}-pages.csv"))
    console.print(f"Saved {stem.name}-ranking.csv, -A.csv, -A-weighted.csv and -pages.csv")


@app.command()
def summarize(
    directory: Annotated[
        Path, typer.Argument(exists=True, file_okay=False, help="Directory of crawl results.")
    ] = Path("data/experiments"),
) -> None:
    """Compare the link graphs of saved crawls, e.g. the results of `experiment`."""
    _print_comparison(directory)


@app.command()
def store(
    crawl_file: CrawlFile,
    fields: Annotated[
        list[ContentField],
        typer.Option(
            "--field",
            default_factory=lambda: list(ContentField),
            show_default="all",
            help="Columns to save, in order. Repeat to pick several.",
        ),
    ],
    separator: Annotated[
        str, typer.Option(help="One-character CSV separator, e.g. ','. Use '\\t' for tab.")
    ] = ";",
    sqlite: Annotated[bool, typer.Option("--sqlite", help="Also save a SQLite database.")] = False,
) -> None:
    """Save page content of a crawl as CSV (and SQLite) next to the crawl file."""
    separator = separator.replace("\\t", "\t")
    if len(separator) != 1:
        raise typer.BadParameter("must be a single character", param_hint="--separator")
    result = CrawlResult.load(crawl_file)
    if not result.contents:
        console.print("[red]No page content in this crawl.[/] Run crawl with --content first.")
        raise typer.Exit(code=1)

    csv_file = crawl_file.with_suffix(".csv")
    write_csv(result.contents, csv_file, fields, separator)
    console.print(f"{len(result.contents)} pages saved to {csv_file}")
    if sqlite:
        sqlite_file = crawl_file.with_suffix(".sqlite")
        write_sqlite(result, sqlite_file)
        console.print(f"Database saved to {sqlite_file}")


CsvDatabase = Annotated[
    Path, typer.Argument(exists=True, dir_okay=False, help="A CSV database saved by `store`.")
]


DocumentCount = Annotated[int, typer.Option(min=1, help="Number of documents to take.")]
MinTerms = Annotated[int, typer.Option(min=1, help="Skip pages with fewer terms than this.")]
TemplateShare = Annotated[
    float,
    typer.Option(min=0.0, max=1.0, help="Drop terms found on more than this share of documents."),
]
MinDocuments = Annotated[
    int, typer.Option(min=1, help="Drop terms found on fewer documents than this.")
]
ArffOutput = Annotated[
    Path | None, typer.Option(help="ARFF file to write (default: next to the database).")
]
WordCounts = Annotated[
    bool,
    typer.Option("--word-counts/--word-presence", help="Weight repeated terms by their count."),
]
TfTransform = Annotated[bool, typer.Option("--tf/--no-tf", help="TF transform: log(1 + f).")]
IdfTransform = Annotated[
    bool, typer.Option("--idf/--no-idf", help="IDF transform: f * log(N / df).")
]
WordsToKeep = Annotated[
    int, typer.Option(min=1, help="Keep only this many most used terms as columns.")
]
NormalizeDocLength = Annotated[
    bool,
    typer.Option(
        "--normalize-doc-length/--no-normalize-doc-length",
        help="Scale every document to the average length, so long pages are not far "
        "from all others just for having many words.",
    ),
]


@dataclass(frozen=True)
class _TermOptions:
    count: int
    min_terms: int
    template_share: float
    min_documents: int
    output: Path | None
    word_counts: bool
    tf: bool
    idf: bool
    words_to_keep: int
    normalize_doc_length: bool


def _term_databases(database_file: Path, options: _TermOptions) -> "TermMatrix":
    """Steps 1-2: save the terms and the term weights of the documents as ARFF."""
    from exploreit.clustering.arff import TERMS_ATTRIBUTES, terms_rows, write_arff
    from exploreit.clustering.terms import collect_documents, database_contents, summarize_terms
    from exploreit.clustering.tfidf import matrix_attributes, matrix_rows, string_to_word_vector

    try:
        contents = database_contents(load_database(database_file))
    except ValueError as error:
        console.print(f"[red]{error}[/]")
        raise typer.Exit(code=1) from error
    documents = collect_documents(
        contents, options.count, options.min_terms, options.template_share, options.min_documents
    )
    if not documents:
        console.print(
            "[red]No page has enough terms.[/] Save the database with text fields "
            "(title, description, keywords, body) or lower --min-terms / --min-documents."
        )
        raise typer.Exit(code=1)

    arff_file = options.output or database_file.with_suffix(".arff")
    write_arff(arff_file, database_file.stem, TERMS_ATTRIBUTES, terms_rows(documents))
    summary = summarize_terms(documents)
    console.print(
        f"{summary.documents} documents, {summary.terms} terms "
        f"({summary.distinct} distinct, {summary.shared} on two or more documents) "
        f"saved to {arff_file}"
    )

    matrix = string_to_word_vector(
        documents,
        output_word_counts=options.word_counts,
        tf_transform=options.tf,
        idf_transform=options.idf,
        words_to_keep=options.words_to_keep,
        normalize_doc_length=options.normalize_doc_length,
    )
    vector_file = arff_file.with_name(f"{arff_file.stem}_tfidf.arff")
    write_arff(
        vector_file, f"{database_file.stem}_tfidf", matrix_attributes(matrix), matrix_rows(matrix)
    )
    console.print(
        f"{len(matrix.urls)} documents x {len(matrix.terms)} term weights saved to {vector_file}"
    )
    return matrix


@app.command()
def arff(
    database_file: CsvDatabase,
    count: DocumentCount = 20,
    min_terms: MinTerms = 6,
    template_share: TemplateShare = 0.8,
    min_documents: MinDocuments = 2,
    output: ArffOutput = None,
    word_counts: WordCounts = True,
    tf: TfTransform = True,
    idf: IdfTransform = True,
    words_to_keep: WordsToKeep = 1000,
    normalize_doc_length: NormalizeDocLength = False,
) -> None:
    """Save pages of a CSV content database as ARFF: their terms, then term weights.

    The first file holds each URL with its terms; the second (`*_tfidf.arff`) holds
    each URL with one weight per term, as Weka's StringToWordVector makes them.
    """
    _term_databases(
        database_file,
        _TermOptions(
            count,
            min_terms,
            template_share,
            min_documents,
            output,
            word_counts,
            tf,
            idf,
            words_to_keep,
            normalize_doc_length,
        ),
    )


@app.command()
def cluster(
    database_file: CsvDatabase,
    count: DocumentCount = 20,
    min_terms: MinTerms = 6,
    template_share: TemplateShare = 0.8,
    min_documents: MinDocuments = 2,
    output: ArffOutput = None,
    word_counts: WordCounts = True,
    tf: TfTransform = True,
    idf: IdfTransform = True,
    words_to_keep: WordsToKeep = 1000,
    normalize_doc_length: NormalizeDocLength = False,
    threshold: Annotated[
        float | None,
        typer.Option(
            min=0.0,
            help="Largest distance of similar documents (default: smallest "
            "giving every document --min-similar similar ones).",
        ),
    ] = None,
    min_similar: Annotated[
        int, typer.Option(min=1, help="Similar documents each one needs, itself included.")
    ] = 3,
    distance: Annotated[
        Distance,
        typer.Option(
            help="Distance between documents in step 3: manhattan (the instruction's example), "
            "cosine or correlation (1 - Pearson r); the last two do not grow with page length."
        ),
    ] = Distance.MANHATTAN,
) -> None:
    """Group pages of a CSV content database and compare grouping algorithms.

    Saves the term and term weight ARFF files, the distance and similarity matrices,
    the threshold trials, the groups (as an ARFF column, string and nominal), every
    algorithm's clusters and their classes to clusters evaluation.
    """
    from exploreit.clustering.pipeline import group_documents, save_report

    matrix = _term_databases(
        database_file,
        _TermOptions(
            count,
            min_terms,
            template_share,
            min_documents,
            output,
            word_counts,
            tf,
            idf,
            words_to_keep,
            normalize_doc_length,
        ),
    )
    try:
        report = group_documents(matrix, threshold, min_similar, distance)
    except ValueError as error:
        console.print(f"[red]{error}[/]")
        raise typer.Exit(code=1) from error

    console.print(
        f"\n{distance.capitalize()} distance, threshold {report.threshold:.4f}: "
        f"{len(report.groups)} groups, sizes "
        f"{[len(group) for group in report.groups]}"
    )
    if len(report.groups) == 1:
        console.print(
            "[yellow]All documents form one group.[/] Try fewer columns (--words-to-keep), "
            "a lower --threshold or other documents."
        )
    groups = Table(title="Groups (step 3c)")
    groups.add_column("group")
    groups.add_column("documents")
    for number, group in enumerate(report.groups, start=1):
        groups.add_row(f"G{number}", " ".join(report.documents[document] for document in group))
    console.print(groups)

    results = Table(title="Classes to clusters (steps 6-7)")
    for column in ("algorithm", "clusters", "incorrect", "classes of clusters"):
        results.add_column(column)
    for run in report.runs:
        evaluation = run.evaluation
        results.add_row(
            run.name,
            str(len(evaluation.counts)),
            f"{evaluation.incorrect} ({evaluation.error_rate:.1%})",
            " ".join(
                f"{cluster}→{name or '-'}" for cluster, name in enumerate(evaluation.group_classes)
            ),
        )
    console.print(results)
    for run in report.runs:
        confusion = Table(title=f"{run.name}: documents of each class in each cluster")
        confusion.add_column("cluster")
        for name in run.evaluation.classes:
            confusion.add_column(name, justify="right")
        for number, row in enumerate(run.evaluation.counts):
            confusion.add_row(str(number), *(str(int(count)) for count in row))
        console.print(confusion)
    tried = ", ".join(f"{k}: {v:.2f}" for k, v in report.em_auto.cv_log_likelihoods.items())
    console.print(f"EM cross-validated log likelihood by number of groups: {tried}")

    folder = (output or database_file).parent
    for path in save_report(report, folder, database_file.stem):
        console.print(f"Saved {path}")


@app.command()
def diff(first: CsvDatabase, second: CsvDatabase) -> None:
    """Compare two CSV content databases: their structure and their content."""
    try:
        databases = load_database(first), load_database(second)
    except ValueError as error:
        console.print(f"[red]{error}[/]")
        raise typer.Exit(code=1) from error
    table = Table(title="Content databases compared")
    table.add_column("")
    table.add_column(first.name, overflow="fold")
    table.add_column(second.name, overflow="fold")
    for label, *values in comparison_rows(*databases):
        if label.isupper():
            table.add_section()
            table.add_row(f"[b]{label}[/]", "", "")
        else:
            table.add_row(label, *map(escape, values))
    console.print(table)


def _headers(lines: list[str]) -> dict[str, str]:
    try:
        return parse_headers(lines)
    except ValueError as error:
        raise typer.BadParameter(str(error), param_hint="--header") from error


def _validated[T](build: Callable[[], T]) -> T:
    """Build a config, turning validation errors into readable messages and exit code 2."""
    try:
        return build()
    except ValidationError as error:
        for problem in error.errors():
            field = ".".join(str(part) for part in problem["loc"])
            console.print(f"[red]Invalid {field}:[/] {escape(problem['msg'])}")
        raise typer.Exit(code=2) from error


def _print_page(page: CrawledPage) -> None:
    colour = "green" if page.status_code < 400 else "red"
    blocked = f" [red]blocked by {page.blocked_by}[/]" if page.blocked_by else ""
    console.print(
        f"[dim]{page.depth}[/] [{colour}]{page.status_code}[/] {escape(page.url)}{blocked}",
        soft_wrap=True,
    )


def _print_comparison(directory: Path) -> None:
    try:
        table = save_comparison(load_results(directory), directory)
    except ValueError as error:
        console.print(f"[red]{error}[/]")
        raise typer.Exit(code=1) from error

    view = Table(title="Crawl parameters compared")
    for column in SUMMARY_COLUMNS:
        view.add_column(
            column.replace("_", " "), justify="left" if column in PARAMETERS else "right"
        )
    for row in table[SUMMARY_COLUMNS].itertuples(index=False):
        view.add_row(*(f"{value:.1f}" if isinstance(value, float) else str(value) for value in row))
    console.print(view)
    console.print(f"Saved {directory / SUMMARY_FILE} and {directory / CHART_FILE}")


def _stats_table(result: CrawlResult) -> Table:
    table = Table(title=f"Link graph of {escape(result.config.start_url)}", show_header=False)
    table.add_row("Crawl", result.config.describe())
    table.add_section()
    for label, value in compute_stats(result).summary():
        table.add_row(label, escape(value))
    return table
