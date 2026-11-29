
"""
NLP pipeline for Thesis-Webscraper.

Coordinates Chinese text preprocessing and
feature extraction.

Features:
- Text cleaning
- Text normalization
- Chinese tokenization
- Stopword removal
- Keyword extraction
- Sentiment analysis
- Optional text embeddings
- Metadata generation
- Dataset storage
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from collections.abc import Callable

import json
import logging

import numpy as np
import pandas as pd

from src.nlp.clean_text import clean_text

from src.nlp.normalize import (
    normalize_dataframe,
    normalization_summary,
)

from src.nlp.tokenize import (
    ChineseTokenizer,
    tokenize_dataframe,
    tokenization_summary,
)

from src.nlp.stopwords import (
    build_stopword_set,
    remove_stopwords,
)

from src.nlp.keywords import (
    calculate_keyword_frequencies,
)

from src.nlp.sentiment import (
    analyze_dataframe,
    sentiment_summary,
)


logger = logging.getLogger(__name__)


@dataclass
class NLPConfig:
    """
    Configuration for the NLP pipeline.
    """

    text_column: str = "body"

    output_dir: Path = Path("data/processed")

    output_name: str = "nlp_features"

    output_format: str = "parquet"

    dictionary_path: Path | None = None

    stopword_file: Path | None = None

    convert_script: bool = False

    apply_stopwords: bool = True

    apply_keywords: bool = True

    apply_sentiment: bool = True

    apply_embeddings: bool = False

    save_output: bool = True


@dataclass
class NLPResult:
    """
    Structured output of the NLP pipeline.
    """

    data: pd.DataFrame

    metadata: dict = field(default_factory=dict)


def validate_config(
    config: NLPConfig,
) -> None:
    """
    Validate NLP configuration.
    """

    if config.output_format not in {
        "csv",
        "parquet",
    }:
        raise ValueError(
            "Output format must be csv or parquet"
        )

    for path in (
        config.dictionary_path,
        config.stopword_file,
    ):
        if path is not None:
            if not Path(path).is_file():
                raise FileNotFoundError(path)


def preprocess_text(
    df: pd.DataFrame,
    config: NLPConfig,
) -> pd.DataFrame:
    """
    Clean and normalize Chinese text.
    """

    if config.text_column not in df.columns:
        raise KeyError(
            f"Missing column: {config.text_column}"
        )

    result = df.copy()

    logger.info("Cleaning text")

    result["cleaned_text"] = (
        result[config.text_column].apply(clean_text)
    )

    logger.info("Normalizing text")

    result = normalize_dataframe(
        result,
        text_column="cleaned_text",
        output_column="normalized_text",
        convert_script=config.convert_script,
    )

    return result


def process_tokens(
    df: pd.DataFrame,
    config: NLPConfig,
) -> pd.DataFrame:
    """
    Tokenize Chinese text and optionally
    remove stopwords.
    """

    logger.info("Initializing Chinese tokenizer")

    tokenizer = ChineseTokenizer(
        dictionary_path=config.dictionary_path,
    )

    logger.info("Tokenizing documents")

    result = tokenize_dataframe(
        df,
        text_column="normalized_text",
        output_column="tokens",
        tokenizer=tokenizer,
    )

    if config.apply_stopwords:

        logger.info("Removing stopwords")

        stopwords = build_stopword_set(
            stopword_file=config.stopword_file,
        )

        result["filtered_tokens"] = (
            result["tokens"].apply(
                lambda tokens: remove_stopwords(
                    tokens,
                    stopwords=stopwords,
                )
            )
        )

    else:
        result["filtered_tokens"] = (
            result["tokens"].apply(list)
        )

    return result


def add_text_statistics(
    df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Generate numerical text statistics.
    """

    result = df.copy()

    result["character_count"] = (
        result["normalized_text"].str.len()
    )

    result["token_count"] = (
        result["tokens"].apply(len)
    )

    result["filtered_token_count"] = (
        result["filtered_tokens"].apply(len)
    )

    result["unique_token_count"] = (
        result["filtered_tokens"].apply(
            lambda tokens: len(set(tokens))
        )
    )

    result["removed_token_count"] = (
        result["token_count"]
        - result["filtered_token_count"]
    )

    result["stopword_removal_rate"] = (
        result["removed_token_count"]
        .div(
            result["token_count"].replace(0, np.nan)
        )
        .fillna(0.0)
    )

    return result


def extract_nlp_features(
    df: pd.DataFrame,
    config: NLPConfig,
    embedding_function: Callable | None = None,
) -> pd.DataFrame:
    """
    Generate keyword, sentiment, and optional
    embedding features.
    """

    result = df.copy()

    # Keyword features
    if config.apply_keywords:

        logger.info("Extracting keyword features")

        keyword_features = (
            calculate_keyword_frequencies(
                result,
                text_column="normalized_text",
            )
        )

        if len(keyword_features) != len(result):
            raise ValueError(
                "Keyword feature row count mismatch"
            )

        for column in keyword_features.columns:
            result[column] = (
                keyword_features[column].to_numpy()
            )

    # Sentiment features
    if config.apply_sentiment:

        logger.info("Performing sentiment analysis")

        result = analyze_dataframe(
            result,
            text_column="cleaned_text",
        )

    # Optional embeddings
    if config.apply_embeddings:

        if embedding_function is None:
            raise ValueError(
                "An embedding function is required"
            )

        logger.info("Generating text embeddings")

        embeddings = np.asarray(
            embedding_function(
                result["cleaned_text"].tolist()
            ),
            dtype=float,
        )

        if (
            embeddings.ndim != 2
            or embeddings.shape[0] != len(result)
        ):
            raise ValueError(
                "Invalid embedding dimensions"
            )

        if not np.isfinite(embeddings).all():
            raise ValueError(
                "Embeddings contain invalid values"
            )

        embedding_df = pd.DataFrame(
            embeddings,
            index=result.index,
            columns=[
                f"embedding_{i}"
                for i in range(embeddings.shape[1])
            ],
        )

        result = pd.concat(
            [result, embedding_df],
            axis=1,
        )

    return result


def generate_nlp_metadata(
    df: pd.DataFrame,
    config: NLPConfig,
    started_at: str,
    duration: float,
) -> dict:
    """
    Generate NLP execution metadata.
    """

    metadata = {
        "status": "completed",
        "started_at": started_at,
        "completed_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "duration_seconds": round(duration, 3),
        "document_count": len(df),
        "column_count": len(df.columns),
        "configuration": {
            "text_column": config.text_column,
            "convert_script": config.convert_script,
            "apply_stopwords": config.apply_stopwords,
            "apply_keywords": config.apply_keywords,
            "apply_sentiment": config.apply_sentiment,
            "apply_embeddings": config.apply_embeddings,
            "dictionary_path": (
                str(config.dictionary_path)
                if config.dictionary_path
                else None
            ),
            "stopword_file": (
                str(config.stopword_file)
                if config.stopword_file
                else None
            ),
        },
        "normalization": normalization_summary(df),
        "tokenization": tokenization_summary(
            df["tokens"]
        ),
        "filtered_tokenization": tokenization_summary(
            df["filtered_tokens"]
        ),
    }

    if config.apply_sentiment:
        metadata["sentiment"] = (
            sentiment_summary(df)
        )

    return metadata


def save_nlp_results(
    result: NLPResult,
    config: NLPConfig,
) -> None:
    """
    Save NLP features and execution metadata.
    """

    output_dir = Path(config.output_dir)

    output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    output_path = output_dir / (
        f"{config.output_name}.{config.output_format}"
    )

    if config.output_format == "csv":

        data = result.data.copy()

        # Preserve token lists as JSON strings.
        for column in (
            "tokens",
            "filtered_tokens",
        ):
            if column in data.columns:
                data[column] = data[column].apply(
                    lambda tokens: json.dumps(
                        tokens,
                        ensure_ascii=False,
                    )
                )

        data.to_csv(
            output_path,
            index=False,
            encoding="utf-8-sig",
        )

    else:
        result.data.to_parquet(
            output_path,
            index=False,
        )

    metadata_path = output_dir / (
        f"{config.output_name}_metadata.json"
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
        "NLP results saved to %s",
        output_path,
    )


def run_nlp_pipeline(
    df: pd.DataFrame,
    config: NLPConfig | None = None,
    embedding_function: Callable | None = None,
) -> NLPResult:
    """
    Execute the complete NLP pipeline.
    """

    if config is None:
        config = NLPConfig()

    validate_config(config)

    if df.empty:
        raise ValueError(
            "Cannot process an empty dataset"
        )

    started_at = datetime.now(
        timezone.utc
    ).isoformat()

    start_time = perf_counter()

    logger.info(
        "Starting NLP pipeline with %d documents",
        len(df),
    )

    try:

        # 1. Clean and normalize text
        result = preprocess_text(
            df,
            config,
        )

        # 2. Tokenization and stopword removal
        result = process_tokens(
            result,
            config,
        )

        # 3. Text statistics
        result = add_text_statistics(result)

        # 4. NLP feature extraction
        result = extract_nlp_features(
            result,
            config,
            embedding_function=embedding_function,
        )

        # 5. Generate execution metadata
        duration = perf_counter() - start_time

        metadata = generate_nlp_metadata(
            result,
            config,
            started_at,
            duration,
        )

        # 6. Construct pipeline output
        output = NLPResult(
            data=result,
            metadata=metadata,
        )

        # 7. Save output
        if config.save_output:
            save_nlp_results(
                output,
                config,
            )

    except Exception:

        logger.exception("NLP pipeline failed")

        raise

    logger.info(
        "NLP pipeline completed in %.2f seconds",
        perf_counter() - start_time,
    )

    return output

