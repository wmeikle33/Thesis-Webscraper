## [2.0.0] — 2025-11-05
### Changed
- Migrated to Selenium 4.x (replaced `find_element_by_*` with `driver.find_element(By, ...)`).
- Switched to explicit waits via `WebDriverWait`/`expected_conditions`.
- New CLI flags: `--headless`, `--delay`, `--jitter`.

### Removed
- Selenium 3 driver management notes.

### Migration
See [MIGRATING.md#1x-to-20].

## [Unreleased] — 2026-11-29

### Added

#### Natural Language Processing (NLP)

- Added Chinese text cleaning and preprocessing utilities.
- Added Unicode normalization and automotive terminology standardization.
- Added Chinese word segmentation using Jieba.
- Added configurable stopword filtering and custom dictionaries.
- Added automotive-specific keyword extraction and frequency analysis.
- Added lexicon-based sentiment analysis for automotive forum discussions.
- Added positive, negative, and neutral sentiment classification.
- Added numerical text statistics and linguistic feature extraction.
- Added optional support for text embeddings.

#### Statistical and Econometric Analysis

- Added numerical feature matrix construction from NLP outputs.
- Added feature aggregation by automotive brand and publication date.
- Added feature standardization and scaling utilities.
- Added Principal Component Analysis (PCA).
- Added Principal Component Regression (PCR).
- Added support for alternative regression models, including Ridge and Lasso.
- Added regression evaluation metrics and statistical diagnostic utilities.
- Added PCA component interpretation and explained variance analysis.
- Added regression coefficient interpretation utilities.
- Added financial market data integration and stock return calculation.
- Added chronological training and testing procedures to reduce data leakage.

#### Pipeline Architecture

- Added `src/pipelines/scraping_pipeline.py` to coordinate web scraping and initial data processing.
- Added `src/pipelines/nlp_pipeline.py` to coordinate text preprocessing and NLP feature extraction.
- Added `src/pipelines/analysis_pipeline.py` to coordinate statistical analysis and regression modeling.
- Added `src/pipelines/full_pipeline.py` to orchestrate the complete research workflow.
- Added configuration dataclasses for individual pipeline stages.
- Added structured pipeline result objects.
- Added support for independent pipeline execution.
- Added support for reusing previously generated intermediate datasets.
- Added execution logging and pipeline-level metadata generation.

#### Data Processing

- Added modular data ingestion utilities.
- Added schema validation and record deduplication.
- Added structured storage for intermediate and analytical datasets.
- Added CSV and Parquet output support.

### Changed

- Expanded the project architecture from a standalone web scraping
  system into an end-to-end NLP and econometric research framework.
- Reorganized source code into specialized scraping, data processing,
  NLP, analysis, and pipeline modules.
- Separated algorithm implementations from pipeline orchestration.
- Updated the README with the expanded repository structure.
- Updated the pipeline architecture diagram to include NLP,
  financial data integration, PCA, and regression analysis.
- Improved the modularity and reproducibility of the research workflow.

### Planned

- Complete end-to-end pipeline integration testing.
- Introduce a unified command-line interface.
- Add external YAML-based configuration.
- Expand financial market data ingestion utilities.
- Integrate TF-IDF features with training-only vocabulary fitting.
- Integrate statistical diagnostics into the analysis pipeline.
- Add walk-forward time-series validation.
- Expand sentiment analysis with pretrained language models.
- Add automated visualization and research reporting.
- Introduce incremental scraping and checkpointing.
