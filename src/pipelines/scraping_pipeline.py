
"""
Scraping pipeline for Thesis-Webscraper.

Coordinates:
- Browser initialization
- Forum crawling
- Data ingestion
- Schema validation
- Deduplication
- Data storage
- Metadata generation

Produces structured datasets for the NLP pipeline.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from collections.abc import Callable
from pathlib import Path
from time import perf_counter

import json
import logging

import pandas as pd


logger = logging.getLogger(__name__)


@dataclass
class ScrapingConfig:
    """
    Configuration for a scraping run.
    """

    list_urls: list[str]

    output_dir: Path = Path("data/raw")

    headless: bool = True

    max_pages: int = 10

    request_delay: float = 2.0

    save_output: bool = True


@dataclass
class ScrapingResult:
    """
    Structured output of the scraping pipeline.
    """

    posts: pd.DataFrame

    comments: pd.DataFrame

    metadata: dict = field(default_factory=dict)


def validate_config(
    config: ScrapingConfig,
) -> None:
    """
    Validate scraping configuration.
    """

    if not config.list_urls:
        raise ValueError("No forum URLs provided")

    if config.max_pages < 1:
        raise ValueError(
            "max_pages must be at least 1"
        )

    if config.request_delay < 0:
        raise ValueError(
            "request_delay cannot be negative"
        )


def validate_records(
    df: pd.DataFrame,
    required_columns: list[str],
) -> pd.DataFrame:
    """
    Validate required columns and remove
    records with missing identifiers.
    """

    result = df.copy()

    if result.empty:
        return result.reindex(
            columns=list(
                dict.fromkeys(
                    list(result.columns)
                    + required_columns
                )
            )
        )

    missing = set(required_columns) - set(
        result.columns
    )

    if missing:
        raise ValueError(
            f"Missing required columns: {sorted(missing)}"
        )

    result = result.dropna(
        subset=required_columns
    )

    for column in required_columns:
        result = result[
            result[column].astype(str).str.strip() != ""
        ]

    return result.reset_index(drop=True)


def process_posts(
    records: list[dict],
) -> pd.DataFrame:
    """
    Convert scraped posts into a DataFrame
    and remove duplicate records.
    """

    df = pd.DataFrame.from_records(records)

    df = validate_records(
        df,
        required_columns=["post_id"],
    )

    df = df.drop_duplicates(
        subset=["post_id"],
        keep="first",
    )

    return df.reset_index(drop=True)


def process_comments(
    records: list[dict],
) -> pd.DataFrame:
    """
    Convert scraped comments into a DataFrame
    and remove duplicate records.
    """

    df = pd.DataFrame.from_records(records)

    df = validate_records(
        df,
        required_columns=[
            "post_id",
            "comment_id",
        ],
    )

    df = df.drop_duplicates(
        subset=["post_id", "comment_id"],
        keep="first",
    )

    return df.reset_index(drop=True)


def generate_metadata(
    config: ScrapingConfig,
    posts: pd.DataFrame,
    comments: pd.DataFrame,
    started_at: str,
    duration: float,
    raw_post_count: int,
    raw_comment_count: int,
) -> dict:
    """
    Generate metadata for reproducibility.
    """

    return {
        "status": "completed",
        "started_at": started_at,
        "completed_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "duration_seconds": round(duration, 3),
        "source_urls": config.list_urls,
        "headless": config.headless,
        "max_pages": config.max_pages,
        "request_delay": config.request_delay,
        "raw_post_count": raw_post_count,
        "raw_comment_count": raw_comment_count,
        "post_count": len(posts),
        "comment_count": len(comments),
        "posts_removed": raw_post_count - len(posts),
        "comments_removed": raw_comment_count - len(comments),
    }


def save_scraping_results(
    result: ScrapingResult,
    output_dir: str | Path,
) -> None:
    """
    Save datasets and metadata.
    """

    output_dir = Path(output_dir)

    output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    result.posts.to_csv(
        output_dir / "posts.csv",
        index=False,
        encoding="utf-8-sig",
    )

    result.comments.to_csv(
        output_dir / "comments.csv",
        index=False,
        encoding="utf-8-sig",
    )

    metadata_path = (
        output_dir / "run_metadata.json"
    )

    with metadata_path.open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            result.metadata,
            file,
            ensure_ascii=False,
            indent=4,
        )

    logger.info(
        "Scraping results saved to %s",
        output_dir,
    )


def run_scraping_pipeline(
    config: ScrapingConfig,
    browser_factory: Callable,
    crawler: Callable,
) -> ScrapingResult:
    """
    Execute the complete scraping pipeline.

    browser_factory:
        Function that initializes a browser.

    crawler:
        Function that accepts a browser and
        scraping configuration and returns:

        (post_records, comment_records)
    """

    validate_config(config)

    started_at = datetime.now(
        timezone.utc
    ).isoformat()

    start_time = perf_counter()

    logger.info("Starting scraping pipeline")

    logger.info(
        "Number of source URLs: %d",
        len(config.list_urls),
    )

    driver = None

    try:
        # 1. Initialize browser
        logger.info("Initializing browser")

        driver = browser_factory(
            headless=config.headless,
        )

        # 2. Crawl forum pages
        logger.info("Crawling forum pages")

        post_records, comment_records = crawler(
            driver=driver,
            config=config,
        )

        logger.info(
            "Collected %d posts and %d comments",
            len(post_records),
            len(comment_records),
        )

    except Exception:
        logger.exception("Scraping pipeline failed")
        raise

    finally:
        # Always close browser resources.
        if driver is not None:
            driver.quit()

    # 3. Process scraped records
    logger.info("Processing post records")

    posts = process_posts(post_records)

    logger.info("Processing comment records")

    comments = process_comments(
        comment_records
    )

    # 4. Generate metadata
    duration = perf_counter() - start_time

    metadata = generate_metadata(
        config=config,
        posts=posts,
        comments=comments,
        started_at=started_at,
        duration=duration,
        raw_post_count=len(post_records),
        raw_comment_count=len(comment_records),
    )

    # 5. Construct output
    result = ScrapingResult(
        posts=posts,
        comments=comments,
        metadata=metadata,
    )

    # 6. Save output
    if config.save_output:
        save_scraping_results(
            result,
            config.output_dir,
        )

    logger.info(
        "Scraping pipeline completed in %.2f seconds",
        duration,
    )

    return result

