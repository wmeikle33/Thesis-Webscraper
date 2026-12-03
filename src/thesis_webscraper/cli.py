
"""
Command-line interface for Thesis-Webscraper.

Supports web scraping, Chinese NLP, sentiment analysis,
statistical modeling, and full research pipeline execution.
"""

import json
import logging

from pathlib import Path
from importlib.metadata import version, PackageNotFoundError

import typer

from rich import print
from rich.table import Table
from rich.console import Console

from thesis_webscraper.config import (
    SECTION_URLS,
    ScrapeConfig,
)

from scraping.crawler import scrape


app = typer.Typer(
    add_completion=False,
    help=(
        "Thesis-Webscraper: Chinese automotive web scraping, "
        "NLP, and econometric research framework."
    ),
)

console = Console()


# ==============================================
# APPLICATION UTILITIES
# ==============================================

def get_version() -> str:
    """
    Retrieve the installed package version.
    """

    try:
        return version("thesis-webscraper")

    except PackageNotFoundError:
        return "development"


def version_callback(value: bool) -> None:
    """
    Display the application version.
    """

    if value:
        print(
            f"Thesis-Webscraper {get_version()}"
        )

        raise typer.Exit()


@app.callback()
def callback(
    show_version: bool = typer.Option(
        False,
        "--version",
        callback=version_callback,
        is_eager=True,
        help="Display the package version.",
    ),
):
    """
    Thesis-Webscraper command-line interface.
    """


def configure_logging(
    verbose: bool = False,
) -> None:
    """
    Configure application logging.
    """

    logging.basicConfig(
        level=(
            logging.DEBUG
            if verbose
            else logging.INFO
        ),
        format=(
            "%(asctime)s - "
            "%(levelname)s - "
            "%(message)s"
        ),
    )


def parse_n_components(
    value: str,
) -> int | float:
    """
    Parse a PCA component count or
    explained variance threshold.
    """

    try:

        if value.isdigit():

            components = int(value)

            if components >= 1:
                return components

        else:

            threshold = float(value)

            if 0 < threshold < 1:
                return threshold

    except ValueError:
        pass

    raise typer.BadParameter(
        "Provide a positive integer or "
        "a variance threshold between 0 and 1."
    )


def load_dataset(path: Path):
    """
    Load a supported dataset format.
    """

    import pandas as pd

    if not path.is_file():
        raise typer.BadParameter(
            f"Dataset not found: {path}"
        )

    suffix = path.suffix.lower()

    if suffix == ".csv":
        return pd.read_csv(path)

    if suffix == ".parquet":
        return pd.read_parquet(path)

    if suffix == ".json":
        return pd.read_json(path)

    if suffix == ".jsonl":
        return pd.read_json(
            path,
            lines=True,
        )

    raise typer.BadParameter(
        f"Unsupported file format: {suffix}"
    )


def display_metrics(metrics: dict) -> None:
    """
    Display regression metrics using Rich.
    """

    table = Table(
        title="Regression Evaluation Results"
    )

    table.add_column("Dataset", style="cyan")
    table.add_column("MAE")
    table.add_column("RMSE")
    table.add_column("R²")
    table.add_column("Directional Accuracy")

    def format_metric(value):

        if value is None:
            return "N/A"

        return f"{value:.4f}"

    for dataset, values in metrics.items():

        table.add_row(
            dataset,
            format_metric(values.get("mae")),
            format_metric(values.get("rmse")),
            format_metric(values.get("r2")),
            format_metric(
                values.get("directional_accuracy")
            ),
        )

    console.print(table)


# ==============================================
# LIST AVAILABLE SECTIONS
# ==============================================

@app.command("sections")
def sections():
    """
    List available Autohome sections.
    """

    table = Table(
        title="Available Autohome Sections"
    )

    table.add_column("Section", style="cyan")
    table.add_column("URL")

    for name, url in SECTION_URLS.items():

        table.add_row(
            str(name),
            str(url),
        )

    console.print(table)


# ==============================================
# WEB SCRAPING
# ==============================================

@app.command()
def run(
    section: str = typer.Option(
        ...,
        "--section",
        help="Autohome section to scrape",
    ),
    pages: int = typer.Option(
        1,
        "--pages",
        min=1,
        help="Number of list pages to crawl",
    ),
    out_dir: Path = typer.Option(
        Path("data/"),
        "--out-dir",
        help="Output directory",
    ),
    headless: bool = typer.Option(
        True,
        "--headless/--no-headless",
        help="Run browser headless",
    ),
    delay_ms: int = typer.Option(
        1200,
        "--delay-ms",
        min=0,
        help="Base delay between requests in ms",
    ),
    jitter: float = typer.Option(
        0.4,
        "--jitter",
        min=0.0,
        help="Random jitter multiplier",
    ),
    max_retries: int = typer.Option(
        2,
        "--max-retries",
        min=0,
        help="Retries for transient failures",
    ),
    save_raw_html: bool = typer.Option(
        False,
        "--save-raw-html/--no-save-raw-html",
        help="Save raw HTML",
    ),
    resume: bool = typer.Option(
        False,
        "--resume/--no-resume",
        help="Resume from prior checkpoint",
    ),
    verbose: bool = typer.Option(
        False,
        "--verbose",
        "-v",
        help="Verbose logging",
    ),
):
    """
    Execute the Autohome scraping pipeline.
    """

    configure_logging(verbose)

    if section not in SECTION_URLS:

        raise typer.BadParameter(
            f"Unknown section: {section}. "
            "Use the sections command to list "
            "available sections."
        )

    out_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    cfg = ScrapeConfig(
        section=section,
        pages=pages,
        out_dir=out_dir,
        headless=headless,
        delay_ms=delay_ms,
        jitter=jitter,
        max_retries=max_retries,
        save_raw_html=save_raw_html,
        resume=resume,
        verbose=verbose,
    )

    print("[bold cyan]Starting scraping...[/]")

    result = scrape(cfg)

    print("[bold green]Done![/bold green]")
    print(f"Posts: {result.posts_count}")
    print(f"Comments: {result.comments_count}")
    print(f"Output: {out_dir.resolve()}")

    summary_path = out_dir / "run_summary.json"

    summary_path.write_text(
        json.dumps(
            result.to_dict(),
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


# ==============================================
# NATURAL LANGUAGE PROCESSING
# ==============================================

@app.command("nlp")
def nlp(
    input_path: Path = typer.Option(
        Path("data/raw/posts.csv"),
        "--input",
        "-i",
        exists=True,
        dir_okay=False,
        help="Input forum dataset",
    ),
    out_dir: Path = typer.Option(
        Path("data/processed"),
        "--out-dir",
    ),
    text_column: str = typer.Option(
        "body",
        "--text-column",
    ),
    output_name: str = typer.Option(
        "nlp_posts",
        "--output-name",
    ),
    sentiment: bool = typer.Option(
        True,
        "--sentiment/--no-sentiment",
    ),
    keywords: bool = typer.Option(
        True,
        "--keywords/--no-keywords",
    ),
    stopwords: bool = typer.Option(
        True,
        "--stopwords/--no-stopwords",
    ),
    convert_script: bool = typer.Option(
        False,
        "--convert-script/--no-convert-script",
    ),
    dictionary_path: Path | None = typer.Option(
        None,
        "--dictionary",
        exists=True,
        dir_okay=False,
    ),
    stopword_file: Path | None = typer.Option(
        None,
        "--stopword-file",
        exists=True,
        dir_okay=False,
    ),
    verbose: bool = typer.Option(
        False,
        "--verbose",
        "-v",
    ),
):
    """
    Execute Chinese NLP and sentiment analysis.
    """

    from pipelines.nlp_pipeline import (
        NLPConfig,
        run_nlp_pipeline,
    )

    configure_logging(verbose)

    df = load_dataset(input_path)

    cfg = NLPConfig(
        text_column=text_column,
        output_dir=out_dir,
        output_name=output_name,
        output_format="parquet",
        apply_sentiment=sentiment,
        apply_keywords=keywords,
        apply_stopwords=stopwords,
        convert_script=convert_script,
        dictionary_path=dictionary_path,
        stopword_file=stopword_file,
        save_output=True,
    )

    print("[bold cyan]Starting NLP pipeline...[/]")

    result = run_nlp_pipeline(
        df=df,
        config=cfg,
    )

    print("[bold green]NLP completed![/]")
    print(f"Documents: {len(result.data)}")
    print(f"Columns: {len(result.data.columns)}")
    print(f"Output: {out_dir.resolve()}")


# ==============================================
# STATISTICAL ANALYSIS
# ==============================================

@app.command("analyze")
def analyze(
    input_path: Path = typer.Option(
        Path("data/processed/nlp_posts.parquet"),
        "--input",
        "-i",
        exists=True,
        dir_okay=False,
    ),
    financial_path: Path = typer.Option(
        Path("data/external/stock_prices.csv"),
        "--financial-data",
        "-f",
        exists=True,
        dir_okay=False,
    ),
    n_components: str = typer.Option(
        "0.95",
        "--n-components",
        help="Component count or variance threshold",
    ),
    test_size: float = typer.Option(
        0.2,
        "--test-size",
    ),
    price_column: str = typer.Option(
        "close",
        "--price-column",
    ),
    out_dir: Path = typer.Option(
        Path("data/results"),
        "--out-dir",
    ),
    verbose: bool = typer.Option(
        False,
        "--verbose",
        "-v",
    ),
):
    """
    Execute PCA and Principal Component Regression.
    """

    from pipelines.analysis_pipeline import (
        AnalysisConfig,
        run_analysis_pipeline,
    )

    configure_logging(verbose)

    if not 0 < test_size < 1:

        raise typer.BadParameter(
            "Test size must be between 0 and 1."
        )

    components = parse_n_components(
        n_components
    )

    nlp_df = load_dataset(input_path)

    financial_df = load_dataset(
        financial_path
    )

    cfg = AnalysisConfig(
        n_components=components,
        test_size=test_size,
        price_column=price_column,
        output_dir=out_dir,
        save_output=True,
    )

    print("[bold cyan]Starting analysis...[/]")

    result = run_analysis_pipeline(
        nlp_df=nlp_df,
        financial_df=financial_df,
        config=cfg,
    )

    print("[bold green]Analysis completed![/]")

    print(
        f"Observations: {len(result.feature_matrix)}"
    )

    print(
        "Principal components: "
        f"{result.metadata['n_components']}"
    )

    display_metrics(result.metrics)

    print(f"Output: {out_dir.resolve()}")


# ==============================================
# FULL RESEARCH PIPELINE
# ==============================================

@app.command("run-all")
def run_all(
    posts_path: Path = typer.Option(
        Path("data/raw/posts.csv"),
        "--posts",
    ),
    comments_path: Path = typer.Option(
        Path("data/raw/comments.csv"),
        "--comments-file",
    ),
    financial_path: Path = typer.Option(
        Path("data/external/stock_prices.csv"),
        "--financial-data",
    ),
    nlp_path: Path = typer.Option(
        Path("data/processed/nlp_posts.parquet"),
        "--nlp-data",
    ),
    skip_nlp: bool = typer.Option(
        False,
        "--skip-nlp",
    ),
    skip_analysis: bool = typer.Option(
        False,
        "--skip-analysis",
    ),
    process_comments: bool = typer.Option(
        False,
        "--comments/--no-comments",
    ),
    n_components: str = typer.Option(
        "0.95",
        "--n-components",
    ),
    test_size: float = typer.Option(
        0.2,
        "--test-size",
    ),
    out_dir: Path = typer.Option(
        Path("data/results"),
        "--out-dir",
    ),
    verbose: bool = typer.Option(
        False,
        "--verbose",
        "-v",
    ),
):
    """
    Execute NLP and analysis using existing
    scraped datasets.
    """

    from pipelines.nlp_pipeline import (
        NLPConfig,
    )

    from pipelines.analysis_pipeline import (
        AnalysisConfig,
    )

    from pipelines.full_pipeline import (
        FullPipelineConfig,
        run_full_pipeline,
    )

    configure_logging(verbose)

    if skip_nlp and skip_analysis:

        raise typer.BadParameter(
            "At least one stage must be enabled."
        )

    if not 0 < test_size < 1:

        raise typer.BadParameter(
            "Test size must be between 0 and 1."
        )

    cfg = FullPipelineConfig(

        nlp_config=NLPConfig(
            apply_sentiment=True,
            apply_keywords=True,
            apply_stopwords=True,
            save_output=True,
        ),

        analysis_config=AnalysisConfig(
            n_components=parse_n_components(
                n_components
            ),
            test_size=test_size,
            output_dir=out_dir,
            save_output=True,
        ),

        run_scraping=False,
        run_nlp=not skip_nlp,
        run_analysis=not skip_analysis,

        process_comments=process_comments,

        posts_path=posts_path,
        comments_path=comments_path,
        nlp_posts_path=nlp_path,
        financial_data_path=financial_path,

        output_dir=out_dir,
        save_metadata=True,
    )

    print(
        "[bold cyan]Starting research pipeline...[/]"
    )

    result = run_full_pipeline(
        config=cfg,
    )

    print(
        "[bold green]Research pipeline completed![/]"
    )

    if result.analysis_result is not None:

        display_metrics(
            result.analysis_result.metrics
        )

    print(
        "Execution time: "
        f"{result.metadata['duration_seconds']:.2f} seconds"
    )


# ==============================================
# PROJECT INFORMATION
# ==============================================

@app.command("info")
def info():
    """
    Display project information.
    """

    table = Table(
        title="Thesis-Webscraper"
    )

    table.add_column(
        "Property",
        style="cyan",
    )

    table.add_column("Value")

    table.add_row(
        "Version",
        get_version(),
    )

    table.add_row(
        "Research Domain",
        "Chinese Electric Vehicle Industry",
    )

    table.add_row(
        "Data Source",
        "Autohome",
    )

    table.add_row(
        "NLP",
        "Chinese Text and Sentiment Analysis",
    )

    table.add_row(
        "Statistical Methods",
        "PCA and PCR",
    )

    table.add_row(
        "Repository",
        "github.com/wmeikle33/Thesis-Webscraper",
    )

    console.print(table)


# ==============================================
# ENTRY POINT
# ==============================================

def main():
    app()


if __name__ == "__main__":
    main()
