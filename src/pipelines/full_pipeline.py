
"""
Full research pipeline for Thesis-Webscraper.

Coordinates:
- Web scraping
- Data processing
- Natural language processing
- Financial data integration
- Principal Component Analysis
- Principal Component Regression
- Model evaluation
- Execution metadata

Supports both complete and partial pipeline runs.
"""

from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from collections.abc import Callable

import json
import logging

import pandas as pd

from src.pipelines.scraping_pipeline import (
    ScrapingConfig,
    ScrapingResult,
    run_scraping_pipeline,
)

from src.pipelines.nlp_pipeline import (
    NLPConfig,
    NLPResult,
    run_nlp_pipeline,
)

from src.pipelines.analysis_pipeline import (
    AnalysisConfig,
    AnalysisResult,
    run_analysis_pipeline,
)


logger = logging.getLogger(__name__)


@dataclass
class FullPipelineConfig:
    """
    Configuration for the complete research pipeline.
    """

    scraping_config: ScrapingConfig | None = None

    nlp_config: NLPConfig = field(
        default_factory=NLPConfig
    )

    analysis_config: AnalysisConfig = field(
        default_factory=AnalysisConfig
    )

    # Enable or disable pipeline stages.
    run_scraping: bool = True

    run_nlp: bool = True

    run_analysis: bool = True

    process_comments: bool = True

    # Existing dataset locations.
    posts_path: Path = Path(
        "data/raw/posts.csv"
    )

    comments_path: Path = Path(
        "data/raw/comments.csv"
    )

    nlp_posts_path: Path = Path(
        "data/processed/nlp_posts.parquet"
    )

    nlp_comments_path: Path = Path(
        "data/processed/nlp_comments.parquet"
    )

    financial_data_path: Path = Path(
        "data/external/stock_prices.csv"
    )

    # Metadata configuration.
    output_dir: Path = Path("data/results")

    save_metadata: bool = True


@dataclass
class FullPipelineResult:
    """
    Structured output of the complete pipeline.
    """

    scraping_result: ScrapingResult | None = None

    nlp_posts_result: NLPResult | None = None

    nlp_comments_result: NLPResult | None = None

    analysis_result: AnalysisResult | None = None

    metadata: dict = field(
        default_factory=dict
    )


def validate_config(
    config: FullPipelineConfig,
) -> None:
    """
    Validate the overall pipeline configuration.
    """

    if not any([
        config.run_scraping,
        config.run_nlp,
        config.run_analysis,
    ]):
        raise ValueError(
            "At least one pipeline stage must be enabled"
        )

    if (
        config.run_scraping
        and config.scraping_config is None
    ):
        raise ValueError(
            "Scraping configuration is required"
        )

    if config.run_nlp and not config.run_scraping:

        if not config.posts_path.is_file():
            raise FileNotFoundError(
                config.posts_path
            )

    if config.run_analysis:

        if not config.financial_data_path.is_file():
            raise FileNotFoundError(
                config.financial_data_path
            )

        if not config.run_nlp:

            if not config.nlp_posts_path.is_file():
                raise FileNotFoundError(
                    config.nlp_posts_path
                )


def load_dataset(
    path: str | Path,
) -> pd.DataFrame:
    """
    Load an existing dataset based on its
    file extension.
    """

    path = Path(path)

    if not path.is_file():
        raise FileNotFoundError(path)

    suffix = path.suffix.lower()

    logger.info(
        "Loading dataset from %s",
        path,
    )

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

    raise ValueError(
        f"Unsupported file format: {suffix}"
    )


def save_pipeline_metadata(
    metadata: dict,
    output_dir: str | Path,
) -> None:
    """
    Save consolidated pipeline metadata.
    """

    output_dir = Path(output_dir)

    output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    output_path = (
        output_dir
        / "full_pipeline_metadata.json"
    )

    with output_path.open(
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(
            metadata,
            file,
            ensure_ascii=False,
            indent=4,
        )

    logger.info(
        "Pipeline metadata saved to %s",
        output_path,
    )


def run_full_pipeline(
    config: FullPipelineConfig,
    browser_factory: Callable | None = None,
    crawler: Callable | None = None,
    embedding_function: Callable | None = None,
) -> FullPipelineResult:
    """
    Execute the complete research pipeline.

    Individual stages can be disabled to reuse
    previously generated datasets.
    """

    validate_config(config)

    if config.run_scraping:
        if browser_factory is None or crawler is None:
            raise ValueError(
                "Browser factory and crawler are required"
            )

    start_time = perf_counter()

    started_at = datetime.now(
        timezone.utc
    ).isoformat()

    result = FullPipelineResult()

    metadata = {
        "status": "running",
        "started_at": started_at,
        "stages": {
            "scraping": {
                "status": "pending"
            },
            "nlp": {
                "status": "pending"
            },
            "analysis": {
                "status": "pending"
            },
        },
    }

    current_stage = None

    posts = None
    comments = None
    nlp_posts = None

    logger.info("=" * 60)
    logger.info("Starting full research pipeline")
    logger.info("=" * 60)

    try:

        # ==========================================
        # STAGE 1: WEB SCRAPING
        # ==========================================

        current_stage = "scraping"

        stage_start = perf_counter()

        if config.run_scraping:

            logger.info(
                "Stage 1: Running scraping pipeline"
            )

            result.scraping_result = (
                run_scraping_pipeline(
                    config=config.scraping_config,
                    browser_factory=browser_factory,
                    crawler=crawler,
                )
            )

            posts = result.scraping_result.posts

            comments = (
                result.scraping_result.comments
            )

            metadata["stages"]["scraping"] = {
                "status": "completed",
                "duration_seconds": round(
                    perf_counter() - stage_start,
                    3,
                ),
                "post_count": len(posts),
                "comment_count": len(comments),
                "details": (
                    result.scraping_result.metadata
                ),
            }

        else:

            logger.info(
                "Stage 1: Skipping web scraping"
            )

            metadata["stages"]["scraping"] = {
                "status": "skipped"
            }

            # Only load raw data if NLP needs it.
            if config.run_nlp:

                posts = load_dataset(
                    config.posts_path
                )

                if (
                    config.process_comments
                    and config.comments_path.is_file()
                ):

                    comments = load_dataset(
                        config.comments_path
                    )

        # ==========================================
        # STAGE 2: NLP
        # ==========================================

        current_stage = "nlp"

        stage_start = perf_counter()

        if config.run_nlp:

            logger.info(
                "Stage 2: Running NLP pipeline"
            )

            if posts is None or posts.empty:
                raise ValueError(
                    "No posts available for NLP"
                )

            # Process posts.
            posts_config = replace(
                config.nlp_config,
                output_name="nlp_posts",
            )

            result.nlp_posts_result = (
                run_nlp_pipeline(
                    df=posts,
                    config=posts_config,
                    embedding_function=embedding_function,
                )
            )

            nlp_posts = (
                result.nlp_posts_result.data
            )

            # Process comments separately.
            if (
                config.process_comments
                and comments is not None
                and not comments.empty
            ):

                logger.info(
                    "Processing forum comments"
                )

                comments_config = replace(
                    config.nlp_config,
                    output_name="nlp_comments",
                )

                result.nlp_comments_result = (
                    run_nlp_pipeline(
                        df=comments,
                        config=comments_config,
                        embedding_function=embedding_function,
                    )
                )

            metadata["stages"]["nlp"] = {
                "status": "completed",
                "duration_seconds": round(
                    perf_counter() - stage_start,
                    3,
                ),
                "posts": (
                    result.nlp_posts_result.metadata
                ),
                "comments": (
                    result.nlp_comments_result.metadata
                    if result.nlp_comments_result
                    is not None
                    else None
                ),
            }

        else:

            logger.info(
                "Stage 2: Skipping NLP"
            )

            metadata["stages"]["nlp"] = {
                "status": "skipped"
            }

            # Only load NLP data if analysis needs it.
            if config.run_analysis:

                nlp_posts = load_dataset(
                    config.nlp_posts_path
                )

        # ==========================================
        # STAGE 3: STATISTICAL ANALYSIS
        # ==========================================

        current_stage = "analysis"

        stage_start = perf_counter()

        if config.run_analysis:

            logger.info(
                "Stage 3: Running analysis pipeline"
            )

            if nlp_posts is None or nlp_posts.empty:
                raise ValueError(
                    "No NLP features available"
                )

            financial_df = load_dataset(
                config.financial_data_path
            )

            result.analysis_result = (
                run_analysis_pipeline(
                    nlp_df=nlp_posts,
                    financial_df=financial_df,
                    config=config.analysis_config,
                )
            )

            metadata["stages"]["analysis"] = {
                "status": "completed",
                "duration_seconds": round(
                    perf_counter() - stage_start,
                    3,
                ),
                "metrics": (
                    result.analysis_result.metrics
                ),
                "details": (
                    result.analysis_result.metadata
                ),
            }

        else:

            logger.info(
                "Stage 3: Skipping analysis"
            )

            metadata["stages"]["analysis"] = {
                "status": "skipped"
            }

        # ==========================================
        # FINALIZE PIPELINE
        # ==========================================

        metadata["status"] = "completed"

    except Exception as error:

        metadata["status"] = "failed"

        metadata["failed_stage"] = current_stage

        metadata["error"] = str(error)

        metadata["error_type"] = (
            type(error).__name__
        )

        if current_stage is not None:

            metadata["stages"][current_stage] = {
                "status": "failed",
                "error": str(error),
            }

        logger.exception(
            "Pipeline failed during stage: %s",
            current_stage,
        )

        raise

    finally:

        metadata["completed_at"] = datetime.now(
            timezone.utc
        ).isoformat()

        metadata["duration_seconds"] = round(
            perf_counter() - start_time,
            3,
        )

        result.metadata = metadata

        if config.save_metadata:

            try:

                save_pipeline_metadata(
                    metadata,
                    config.output_dir,
                )

            except Exception:

                # Avoid masking an earlier pipeline error.
                if metadata["status"] == "failed":
                    logger.exception(
                        "Failed to save pipeline metadata"
                    )
                else:
                    raise

    logger.info("=" * 60)

    logger.info(
        "Full pipeline completed in %.2f seconds",
        metadata["duration_seconds"],
    )

    logger.info("=" * 60)

    return result

