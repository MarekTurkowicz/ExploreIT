from pathlib import Path

import respx
from typer.testing import CliRunner

from exploreit import __version__
from exploreit.cli import app
from exploreit.config import CrawlConfig
from exploreit.crawler import CrawlResult
from exploreit.models import CrawledPage, Edge, LinkKind

runner = CliRunner()


def test_version_command_prints_version() -> None:
    result = runner.invoke(app, ["version"])

    assert result.exit_code == 0
    assert __version__ in result.stdout


def test_crawl_command_saves_result(respx_mock: respx.MockRouter, tmp_path: Path) -> None:
    respx_mock.get("https://example.com/").respond(html='<a href="/about">About</a>')
    respx_mock.get("https://example.com/about").respond(html="<p>About</p>")
    output = tmp_path / "crawl.json"

    args = ["crawl", "https://example.com", "--strategy", "dfs", "--delay", "0"]
    result = runner.invoke(app, [*args, "--ignore-robots", "-o", str(output)])

    assert result.exit_code == 0, result.output
    assert "Graph depth" in result.output
    saved = CrawlResult.load(output)
    assert [page.url for page in saved.pages] == [
        "https://example.com/",
        "https://example.com/about",
    ]
    assert saved.config.strategy == "dfs"


def test_crawl_command_rejects_invalid_options() -> None:
    result = runner.invoke(app, ["crawl", "not-a-url", "--max-pages", "0"])

    assert result.exit_code == 2
    assert "start_url" in result.output
    assert "max_pages" in result.output


def test_stats_command_prints_graph_structure(tmp_path: Path) -> None:
    page = CrawledPage(
        url="https://example.com/", depth=0, status_code=200, content_type="text/html"
    )
    edge = Edge(source=page.url, target="https://example.com/about", kind=LinkKind.ANCHOR)
    crawl_file = tmp_path / "crawl.json"
    CrawlResult(config=CrawlConfig(start_url=page.url), pages=[page], edges=[edge], failed={}).save(
        crawl_file
    )

    result = runner.invoke(app, ["stats", str(crawl_file)])

    assert result.exit_code == 0, result.output
    assert "Graph depth" in result.output
    assert "Links on start page" in result.output


def test_stats_command_requires_existing_file(tmp_path: Path) -> None:
    result = runner.invoke(app, ["stats", str(tmp_path / "missing.json")])

    assert result.exit_code == 2


def test_graph_command_writes_html_and_gexf(tmp_path: Path) -> None:
    page = CrawledPage(
        url="https://example.com/", depth=0, status_code=200, content_type="text/html"
    )
    crawl_file = tmp_path / "crawl.json"
    CrawlResult(config=CrawlConfig(start_url=page.url), pages=[page], edges=[], failed={}).save(
        crawl_file
    )

    result = runner.invoke(app, ["graph", str(crawl_file), "--gexf"])

    assert result.exit_code == 0, result.output
    assert (tmp_path / "crawl.html").exists()
    assert (tmp_path / "crawl.gexf").exists()


def test_plots_command_saves_charts(tmp_path: Path) -> None:
    page = CrawledPage(
        url="https://example.com/", depth=0, status_code=200, content_type="text/html"
    )
    crawl_file = tmp_path / "crawl.json"
    CrawlResult(config=CrawlConfig(start_url=page.url), pages=[page], edges=[], failed={}).save(
        crawl_file
    )

    result = runner.invoke(app, ["plots", str(crawl_file)])

    assert result.exit_code == 0, result.output
    assert (tmp_path / "crawl-levels.png").exists()
    assert (tmp_path / "crawl-out-links.png").exists()


def test_experiment_command_compares_crawls(respx_mock: respx.MockRouter, tmp_path: Path) -> None:
    respx_mock.get("https://example.com/").respond(html='<a href="/a">A</a>')
    respx_mock.get("https://example.com/a").respond(html="<p>A</p>")
    args = ["experiment", "https://example.com", "--strategy", "bfs", "--strategy", "dfs"]
    args += ["--scope", "server", "--links", "hyperlinks", "--delay", "0", "--ignore-robots"]

    result = runner.invoke(app, [*args, "-o", str(tmp_path)])

    assert result.exit_code == 0, result.output
    assert "dfs-server-hyperlinks: 2 pages" in result.output
    assert (tmp_path / "summary.csv").read_text().count("\n") == 3
    assert (tmp_path / "comparison.png").exists()

    rerun = runner.invoke(app, ["summarize", str(tmp_path)])
    assert rerun.exit_code == 0, rerun.output


def test_experiment_command_rejects_invalid_options() -> None:
    result = runner.invoke(app, ["experiment", "not-a-url", "--scope", "server"])

    assert result.exit_code == 2
    assert "start_url" in result.output


def test_store_and_diff_commands(respx_mock: respx.MockRouter, tmp_path: Path) -> None:
    respx_mock.get("https://example.com/").respond(
        html='<title>Home</title><meta name="keywords" content="a,b"><a href="/x">X</a>'
    )
    respx_mock.get("https://example.com/x").respond(html="<title>X</title>")
    base = ["crawl", "https://example.com", "--delay", "0", "--ignore-robots", "--content"]
    runner.invoke(app, [*base, "-o", str(tmp_path / "a.json")])
    runner.invoke(app, [*base, "--max-depth", "0", "-o", str(tmp_path / "b.json")])

    stored = runner.invoke(
        app,
        ["store", str(tmp_path / "a.json"), "--field", "url", "--field", "keywords", "--sqlite"],
    )
    runner.invoke(app, ["store", str(tmp_path / "b.json"), "--separator", ";"])
    compared = runner.invoke(app, ["diff", str(tmp_path / "a.csv"), str(tmp_path / "b.csv")])

    assert stored.exit_code == 0, stored.output
    assert (tmp_path / "a.csv").read_text(encoding="utf-8-sig").splitlines()[1] == (
        "https://example.com/;a, b"
    )
    assert (tmp_path / "a.sqlite").exists()
    assert compared.exit_code == 0, compared.output
    assert "Pages only here" in compared.output
    assert "semicolon" in compared.output


def test_store_command_needs_content(tmp_path: Path) -> None:
    crawl_file = tmp_path / "crawl.json"
    CrawlResult(
        config=CrawlConfig(start_url="https://example.com/"), pages=[], edges=[], failed={}
    ).save(crawl_file)

    result = runner.invoke(app, ["store", str(crawl_file)])

    assert result.exit_code == 1
    assert "--content" in result.output


def test_summarize_empty_directory(tmp_path: Path) -> None:
    result = runner.invoke(app, ["summarize", str(tmp_path)])

    assert result.exit_code == 1
    assert "no crawl results" in result.output


def test_store_rejects_long_separator(tmp_path: Path) -> None:
    crawl_file = tmp_path / "crawl.json"
    CrawlResult(
        config=CrawlConfig(start_url="https://example.com/"), pages=[], edges=[], failed={}
    ).save(crawl_file)

    result = runner.invoke(app, ["store", str(crawl_file), "--separator", ";;"])

    assert result.exit_code == 2
    assert "single character" in result.output


def test_crawl_command_reports_blocked_pages(respx_mock: respx.MockRouter, tmp_path: Path) -> None:
    route = respx_mock.get("https://example.com/").respond(403, headers={"x-dd-b": "2"})

    args = ["crawl", "https://example.com", "--delay", "0", "--ignore-robots"]
    args += ["--user-agent", "Test/1", "--header", "Accept-Language: pl"]
    result = runner.invoke(app, [*args, "-o", str(tmp_path / "c.json")])

    assert result.exit_code == 0, result.output
    assert "blocked by DataDome" in result.output
    assert route.calls.last.request.headers["Accept-Language"] == "pl"
    saved = CrawlResult.load(tmp_path / "c.json")
    assert saved.pages[0].blocked_by == "DataDome"
    assert saved.config.user_agent == "Test/1"


def test_crawl_command_rejects_bad_header() -> None:
    result = runner.invoke(app, ["crawl", "https://example.com", "--header", "nocolon"])

    assert result.exit_code == 2


def test_rank_command_prints_and_saves_rankings(tmp_path: Path) -> None:
    pages = [f"https://example.com/{name}" for name in ("", "a", "b")]
    edges = [
        Edge(source=pages[0], target=pages[1], kind=LinkKind.ANCHOR),
        Edge(source=pages[1], target=pages[2], kind=LinkKind.ANCHOR),
        Edge(source=pages[2], target=pages[0], kind=LinkKind.ANCHOR),
    ]
    crawl_file = tmp_path / "crawl.json"
    CrawlResult(
        config=CrawlConfig(start_url=pages[0]),
        pages=[
            CrawledPage(url=p, depth=0, status_code=200, content_type="text/html") for p in pages
        ],
        edges=edges,
        failed={},
    ).save(crawl_file)

    result = runner.invoke(app, ["rank", str(crawl_file), "--smoothing", "0.2"])

    assert result.exit_code == 0, result.output
    assert "eigenvector" in result.output
    assert "P1 → P2 → P3 → P1" in result.output
    assert (tmp_path / "crawl-ranking.csv").exists()
    assert (tmp_path / "crawl-A-weighted.csv").exists()


def test_arff_command_saves_terms_database(tmp_path: Path) -> None:
    database = tmp_path / "pages.csv"
    database.write_text(
        "url,title,body\n"
        "https://example.com/a,Kot,kot pies ryba alpha beta\n"
        "https://example.com/b,Ryba,kot ryba gamma delta epsilon zeta\n",
        encoding="utf-8",
    )

    result = runner.invoke(app, ["arff", str(database), "--template-share", "1"])

    assert result.exit_code == 0, result.output
    assert "2 documents" in result.output
    lines = (tmp_path / "pages.arff").read_text(encoding="utf-8").splitlines()
    assert "@attribute terms string" in lines
    assert "https://example.com/a,'kot kot ryba'" in lines


def test_arff_command_needs_text_fields(tmp_path: Path) -> None:
    database = tmp_path / "pages.csv"
    database.write_text("url,keywords\nhttps://example.com/a,\n", encoding="utf-8")

    result = runner.invoke(app, ["arff", str(database)])

    assert result.exit_code == 1
    assert "text fields" in result.output


def test_arff_command_saves_tf_idf_weights(tmp_path: Path) -> None:
    database = tmp_path / "pages.csv"
    database.write_text(
        "url,body\n"
        "https://example.com/a,kot kot pies ryba alpha beta\n"
        "https://example.com/b,kot ryba gamma delta epsilon zeta\n"
        "https://example.com/c,pies ryba theta iota kappa sigma\n",
        encoding="utf-8",
    )

    result = runner.invoke(app, ["arff", str(database), "--template-share", "1"])

    assert result.exit_code == 0, result.output
    lines = (tmp_path / "pages_tfidf.arff").read_text(encoding="utf-8").splitlines()
    assert lines[2:6] == [
        "@attribute url string",
        "@attribute kot numeric",
        "@attribute pies numeric",
        "@attribute ryba numeric",
    ]
    assert lines[-1].startswith("https://example.com/c,0,")


def test_cluster_command_groups_documents_and_saves_results(tmp_path: Path) -> None:
    rows = [
        *(f"https://cats.pl/{n},kot mruczy kot miauczy mleko kot{n % 3} sierść" for n in range(4)),
        *(
            f"https://cars.pl/{n},auto silnik auto opony benzyna auto{n % 3} droga"
            for n in range(4)
        ),
    ]
    database = tmp_path / "pages.csv"
    database.write_text("url,body\n" + "\n".join(rows) + "\n", encoding="utf-8")

    result = runner.invoke(app, ["cluster", str(database), "--min-documents", "1"])

    assert result.exit_code == 0, result.output
    assert "2 groups" in result.output
    assert "SimpleKMeans" in result.output
    for suffix in ("distances.csv", "similarity.csv", "documents.csv", "evaluation.csv"):
        assert (tmp_path / f"pages_{suffix}").exists()
    nominal = (tmp_path / "pages_groups_nominal.arff").read_text(encoding="utf-8")
    assert "@attribute cluster {G1,G2}" in nominal or "@attribute cluster {G2,G1}" in nominal


def test_cluster_command_rejects_too_few_documents(tmp_path: Path) -> None:
    database = tmp_path / "pages.csv"
    database.write_text(
        "url,body\nhttps://a.pl/,kot pies ryba mysz koza krowa\n"
        "https://b.pl/,kot pies ryba mysz koza owca\n",
        encoding="utf-8",
    )

    args = ["cluster", str(database), "--min-documents", "1", "--template-share", "1"]
    result = runner.invoke(app, args)

    assert result.exit_code == 1
    assert "cannot form sets" in result.output


def test_cluster_command_accepts_another_distance(tmp_path: Path) -> None:
    rows = [
        *(f"https://cats.pl/{n},kot mruczy kot miauczy mleko kot{n % 3} sierść" for n in range(4)),
        *(
            f"https://cars.pl/{n},auto silnik auto opony benzyna auto{n % 3} droga"
            for n in range(4)
        ),
    ]
    database = tmp_path / "pages.csv"
    database.write_text("url,body\n" + "\n".join(rows) + "\n", encoding="utf-8")

    args = ["cluster", str(database), "--min-documents", "1", "--distance", "correlation"]
    result = runner.invoke(app, args)

    assert result.exit_code == 0, result.output
    assert "Correlation distance" in result.output
