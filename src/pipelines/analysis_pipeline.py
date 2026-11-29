
"""
Analysis pipeline for Thesis-Webscraper.

Coordinates:
- Numerical feature selection
- NLP feature aggregation
- Financial data preparation
- Temporal alignment
- Chronological train/test splitting
- Feature standardization
- Principal Component Analysis
- Principal Component Regression
- Model evaluation
- Results interpretation
- Metadata generation
- Output storage
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

import json
import logging

import joblib
import numpy as np
import pandas as pd

from sklearn.decomposition import PCA
from sklearn.linear_model import LinearRegression
from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    r2_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler


logger = logging.getLogger(__name__)


@dataclass
class AnalysisConfig:
    """
    Configuration for the analysis pipeline.
    """

    date_column: str = "created_at"

    financial_date_column: str = "date"

    group_column: str = "brand"

    price_column: str = "close"

    target_column: str = "stock_return"

    feature_columns: list[str] | None = None

    n_components: int | float = 0.95

    test_size: float = 0.2

    output_dir: Path = Path("data/results")

    save_output: bool = True


@dataclass
class AnalysisResult:
    """
    Structured output of the analysis pipeline.
    """

    model: Pipeline

    feature_matrix: pd.DataFrame

    predictions: pd.DataFrame

    pca_loadings: pd.DataFrame

    explained_variance: pd.DataFrame

    regression_coefficients: pd.DataFrame

    metrics: dict = field(default_factory=dict)

    metadata: dict = field(default_factory=dict)


def validate_config(
    config: AnalysisConfig,
) -> None:
    """
    Validate analysis configuration.
    """

    if not 0 < config.test_size < 1:
        raise ValueError(
            "test_size must be between 0 and 1"
        )

    if isinstance(config.n_components, int):

        if config.n_components < 1:
            raise ValueError(
                "n_components must be positive"
            )

    elif isinstance(config.n_components, float):

        if not 0 < config.n_components < 1:
            raise ValueError(
                "Variance threshold must be between 0 and 1"
            )

    else:
        raise TypeError(
            "n_components must be an integer or float"
        )


def select_feature_columns(
    df: pd.DataFrame,
    config: AnalysisConfig,
) -> list[str]:
    """
    Select numerical NLP features while
    excluding identifiers and metadata.
    """

    if config.feature_columns is not None:

        missing = (
            set(config.feature_columns)
            - set(df.columns)
        )

        if missing:
            raise KeyError(
                f"Missing features: {sorted(missing)}"
            )

        features = config.feature_columns

    else:

        text_features = {
            "character_count",
            "token_count",
            "filtered_token_count",
            "unique_token_count",
            "removed_token_count",
            "stopword_removal_rate",
            "sentiment_score",
        }

        features = [
            column
            for column in df.columns
            if (
                column in text_features
                or column.startswith("keyword_")
                or column.startswith("embedding_")
            )
            and pd.api.types.is_numeric_dtype(
                df[column]
            )
        ]

    if not features:
        raise ValueError(
            "No numerical NLP features found"
        )

    return features


def aggregate_nlp_features(
    df: pd.DataFrame,
    feature_columns: list[str],
    config: AnalysisConfig,
) -> pd.DataFrame:
    """
    Aggregate document-level NLP features
    by automotive brand and publication date.
    """

    result = df.copy()

    result["date"] = pd.to_datetime(
        result[config.date_column],
        errors="raise",
    ).dt.normalize()

    result = result.dropna(
        subset=[config.group_column, "date"]
    )

    grouped = result.groupby(
        [config.group_column, "date"]
    )

    aggregated = (
        grouped[feature_columns]
        .mean()
        .reset_index()
    )

    counts = (
        grouped.size()
        .reset_index(name="post_count")
    )

    aggregated = aggregated.merge(
        counts,
        on=[config.group_column, "date"],
        validate="one_to_one",
    )

    return aggregated


def prepare_financial_data(
    df: pd.DataFrame,
    config: AnalysisConfig,
) -> pd.DataFrame:
    """
    Calculate daily stock returns for
    each automotive company.
    """

    result = df.copy()

    result["date"] = pd.to_datetime(
        result[config.financial_date_column],
        errors="raise",
    ).dt.normalize()

    result[config.price_column] = pd.to_numeric(
        result[config.price_column],
        errors="raise",
    )

    result = result.dropna(
        subset=[
            config.group_column,
            "date",
            config.price_column,
        ]
    )

    if (result[config.price_column] <= 0).any():
        raise ValueError(
            "Stock prices must be positive"
        )

    if result.duplicated(
        [config.group_column, "date"]
    ).any():
        raise ValueError(
            "Duplicate brand-date financial records"
        )

    result = result.sort_values(
        [config.group_column, "date"]
    )

    result[config.target_column] = (
        result.groupby(config.group_column)[
            config.price_column
        ].pct_change(fill_method=None)
    )

    return result.dropna(
        subset=[config.target_column]
    )


def align_financial_data(
    nlp_df: pd.DataFrame,
    financial_df: pd.DataFrame,
    feature_columns: list[str],
    config: AnalysisConfig,
) -> pd.DataFrame:
    """
    Align NLP features with the next available
    trading session for each automotive brand.

    Weekend and holiday discussions are mapped
    to the next trading session.
    """

    aligned_frames = []

    for brand, group in nlp_df.groupby(
        config.group_column
    ):

        financial = financial_df[
            financial_df[config.group_column] == brand
        ].sort_values("date")

        if financial.empty:
            continue

        group = group.sort_values("date").copy()

        group = group.rename(
            columns={"date": "discussion_date"}
        )

        financial = financial[
            ["date", config.target_column]
        ].rename(
            columns={"date": "target_date"}
        )

        aligned = pd.merge_asof(
            group,
            financial,
            left_on="discussion_date",
            right_on="target_date",
            direction="forward",
            allow_exact_matches=False,
        )

        aligned = aligned.dropna(
            subset=["target_date"]
        )

        aligned_frames.append(aligned)

    if not aligned_frames:
        raise ValueError(
            "No matching NLP and financial data"
        )

    combined = pd.concat(
        aligned_frames,
        ignore_index=True,
    )

    if combined.empty:
        raise ValueError(
            "No matching trading sessions"
        )

    # Weight daily feature averages by post count
    # when several calendar days map to one session.
    for column in feature_columns:
        combined[column] = (
            combined[column]
            * combined["post_count"]
        )

    aggregation = {
        column: "sum"
        for column in feature_columns
    }

    aggregation["post_count"] = "sum"
    aggregation[config.target_column] = "first"

    combined = (
        combined.groupby(
            [config.group_column, "target_date"],
            as_index=False,
        )
        .agg(aggregation)
    )

    for column in feature_columns:
        combined[column] = (
            combined[column]
            / combined["post_count"]
        )

    return combined.sort_values(
        ["target_date", config.group_column]
    ).reset_index(drop=True)


def chronological_split(
    df: pd.DataFrame,
    test_size: float,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Split observations by unique trading dates.

    All companies observed on the same date
    remain in the same partition.
    """

    dates = (
        df["target_date"]
        .drop_duplicates()
        .sort_values()
        .tolist()
    )

    split_index = int(
        len(dates) * (1 - test_size)
    )

    if split_index < 1 or split_index >= len(dates):
        raise ValueError(
            "Insufficient dates for train/test split"
        )

    cutoff = dates[split_index]

    train = df[
        df["target_date"] < cutoff
    ].copy()

    test = df[
        df["target_date"] >= cutoff
    ].copy()

    return train, test


def fit_pcr_model(
    X_train: pd.DataFrame,
    y_train: pd.Series,
    config: AnalysisConfig,
) -> Pipeline:
    """
    Fit a Principal Component Regression model.

    Standardization and PCA are fitted
    exclusively on the training dataset.
    """

    model = Pipeline([
        (
            "scaler",
            StandardScaler(),
        ),
        (
            "pca",
            PCA(
                n_components=config.n_components,
                svd_solver="full",
            ),
        ),
        (
            "regression",
            LinearRegression(),
        ),
    ])

    model.fit(
        X_train,
        y_train,
    )

    return model


def evaluate_model(
    y_true,
    y_pred,
) -> dict:
    """
    Calculate regression evaluation metrics.
    """

    y_true = np.asarray(y_true)
    y_pred = np.asarray(y_pred)

    mse = mean_squared_error(
        y_true,
        y_pred,
    )

    return {
        "mae": float(
            mean_absolute_error(y_true, y_pred)
        ),
        "mse": float(mse),
        "rmse": float(np.sqrt(mse)),
        "r2": (
            float(r2_score(y_true, y_pred))
            if len(y_true) > 1
            and np.var(y_true) > 0
            else None
        ),
        "directional_accuracy": float(
            np.mean(
                np.sign(y_true)
                == np.sign(y_pred)
            )
        ),
    }


def extract_pca_results(
    model: Pipeline,
    feature_columns: list[str],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Extract PCA component weights and
    explained variance statistics.
    """

    pca = model.named_steps["pca"]

    component_names = [
        f"PC{i + 1}"
        for i in range(pca.n_components_)
    ]

    loadings = pd.DataFrame(
        pca.components_.T,
        index=feature_columns,
        columns=component_names,
    )

    loadings.index.name = "feature"

    explained_variance = pd.DataFrame({
        "component": component_names,
        "explained_variance": (
            pca.explained_variance_
        ),
        "explained_variance_ratio": (
            pca.explained_variance_ratio_
        ),
        "cumulative_variance": np.cumsum(
            pca.explained_variance_ratio_
        ),
    })

    return loadings, explained_variance


def extract_regression_coefficients(
    model: Pipeline,
) -> pd.DataFrame:
    """
    Extract regression coefficients for
    each principal component.
    """

    regression = model.named_steps[
        "regression"
    ]

    coefficients = regression.coef_

    return pd.DataFrame({
        "component": [
            f"PC{i + 1}"
            for i in range(len(coefficients))
        ],
        "coefficient": coefficients,
    })


def save_analysis_results(
    result: AnalysisResult,
    config: AnalysisConfig,
) -> None:
    """
    Save statistical outputs and fitted model.
    """

    output_dir = Path(config.output_dir)

    output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    result.feature_matrix.to_csv(
        output_dir / "feature_matrix.csv",
        index=False,
    )

    result.predictions.to_csv(
        output_dir / "predictions.csv",
        index=False,
    )

    result.pca_loadings.to_csv(
        output_dir / "pca_loadings.csv",
    )

    result.explained_variance.to_csv(
        output_dir / "explained_variance.csv",
        index=False,
    )

    result.regression_coefficients.to_csv(
        output_dir / "regression_coefficients.csv",
        index=False,
    )

    with (
        output_dir / "metrics.json"
    ).open("w", encoding="utf-8") as file:

        json.dump(
            result.metrics,
            file,
            indent=4,
        )

    with (
        output_dir / "analysis_metadata.json"
    ).open("w", encoding="utf-8") as file:

        json.dump(
            result.metadata,
            file,
            indent=4,
        )

    joblib.dump(
        result.model,
        output_dir / "pcr_model.joblib",
    )

    logger.info(
        "Analysis results saved to %s",
        output_dir,
    )


def run_analysis_pipeline(
    nlp_df: pd.DataFrame,
    financial_df: pd.DataFrame,
    config: AnalysisConfig | None = None,
) -> AnalysisResult:
    """
    Execute the complete statistical
    analysis pipeline.
    """

    if config is None:
        config = AnalysisConfig()

    validate_config(config)

    started_at = datetime.now(
        timezone.utc
    ).isoformat()

    start_time = perf_counter()

    logger.info("Starting analysis pipeline")

    # 1. Select NLP features
    feature_columns = select_feature_columns(
        nlp_df,
        config,
    )

    logger.info(
        "Selected %d NLP features",
        len(feature_columns),
    )

    # 2. Remove invalid feature observations
    nlp_df = nlp_df.replace(
        [np.inf, -np.inf],
        np.nan,
    ).dropna(subset=feature_columns)

    # 3. Aggregate NLP features
    aggregated = aggregate_nlp_features(
        nlp_df,
        feature_columns,
        config,
    )

    # 4. Prepare financial data
    financial = prepare_financial_data(
        financial_df,
        config,
    )

    # 5. Align NLP and financial data
    dataset = align_financial_data(
        aggregated,
        financial,
        feature_columns,
        config,
    )

    feature_columns = [
        *feature_columns,
        "post_count",
    ]

    # 6. Remove invalid observations
    dataset = dataset.replace(
        [np.inf, -np.inf],
        np.nan,
    ).dropna(
        subset=[
            *feature_columns,
            config.target_column,
        ]
    )

    # 7. Chronological train/test split
    train, test = chronological_split(
        dataset,
        config.test_size,
    )

    # Remove constant features using training
    # data only.
    feature_columns = [
        column
        for column in feature_columns
        if train[column].nunique() > 1
    ]

    if not feature_columns:
        raise ValueError(
            "No nonconstant training features"
        )

    X_train = train[feature_columns]
    y_train = train[config.target_column]

    X_test = test[feature_columns]
    y_test = test[config.target_column]

    # 8. Fit PCR model
    model = fit_pcr_model(
        X_train,
        y_train,
        config,
    )

    # 9. Generate predictions
    train_predictions = model.predict(X_train)

    test_predictions = model.predict(X_test)

    # 10. Evaluate model
    metrics = {
        "train": evaluate_model(
            y_train,
            train_predictions,
        ),
        "test": evaluate_model(
            y_test,
            test_predictions,
        ),
        "zero_return_baseline": evaluate_model(
            y_test,
            np.zeros(len(y_test)),
        ),
    }

    # 11. Construct prediction dataset
    predictions = test[
        [
            config.group_column,
            "target_date",
            config.target_column,
        ]
    ].copy()

    predictions["predicted_return"] = (
        test_predictions
    )

    predictions["residual"] = (
        predictions[config.target_column]
        - predictions["predicted_return"]
    )

    # 12. Extract PCA results
    loadings, explained_variance = (
        extract_pca_results(
            model,
            feature_columns,
        )
    )

    # 13. Extract regression coefficients
    coefficients = (
        extract_regression_coefficients(model)
    )

    # 14. Generate metadata
    metadata = {
        "status": "completed",
        "started_at": started_at,
        "completed_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "duration_seconds": round(
            perf_counter() - start_time,
            3,
        ),
        "observation_count": len(dataset),
        "training_count": len(train),
        "testing_count": len(test),
        "training_start": str(
            train["target_date"].min()
        ),
        "training_end": str(
            train["target_date"].max()
        ),
        "testing_start": str(
            test["target_date"].min()
        ),
        "testing_end": str(
            test["target_date"].max()
        ),
        "feature_count": len(feature_columns),
        "feature_columns": feature_columns,
        "n_components": int(
            model.named_steps["pca"].n_components_
        ),
        "total_explained_variance": float(
            explained_variance[
                "explained_variance_ratio"
            ].sum()
        ),
        "target_column": config.target_column,
        "target_horizon": "next_trading_session",
        "model": "Principal Component Regression",
    }

    # 15. Construct output
    result = AnalysisResult(
        model=model,
        feature_matrix=dataset,
        predictions=predictions,
        pca_loadings=loadings,
        explained_variance=explained_variance,
        regression_coefficients=coefficients,
        metrics=metrics,
        metadata=metadata,
    )

    # 16. Save results
    if config.save_output:
        save_analysis_results(
            result,
            config,
        )

    logger.info(
        "Analysis completed in %.2f seconds",
        perf_counter() - start_time,
    )

    return result

