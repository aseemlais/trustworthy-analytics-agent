# Task 20.1 — Query feature engineering

The local extractor describes an English retail question before any model runs. It has no network, database or third-party dependencies. It leaves model choice to the next routing policy. The live agent is unchanged.

## Try it

From api, run the following and enter a question.

    uv run --frozen python app/routing_features.py

For “Compare quarterly gross margins by product category” the extractor flags grouping, aggregation, time, comparison, period comparison, money and return adjustment. It estimates four tables. Orders supply status and dates, order items supply quantities and prices, products supply category and cost, and returns adjust the margin.

## How to use the features

Call extract(question) from app.routing_features. Read the immutable named fields for a rule or call vector() for numeric inputs in COLUMNS order. Save VERSION and the column names with any fitted model. Version 1 has three counts and twelve binary flags.

| Inputs | Meaning |
|---|---|
| word_count, explicit_date_count | Normalized tokens excluding percent signs, and ISO-shaped dates. Each such date counts as one token. |
| estimated_tables | Inferred schema footprint, including paths connecting entities. Zero means no match. |
| aggregate, distinct, grouping | Evidence for totals, uniqueness and grouped summaries |
| ranking, window | Ranking words and hints of running or rolling operations |
| temporal, comparison, period_comparison | Time cues, comparisons and their co-occurrence |
| ratio, return_adjustment, missing_values, monetary | Percentages and rates, net calculations, absent values and currency-related concepts |

## Private preparation

Run from api with the approved question file installed. Redirect to a private path outside Git.

    uv run --frozen python routing_dataset.py > ../../dev-features.json

The command checks the benchmark digest and extracts only development rows. The 120 by 15 matrix keeps IDs separate for later joins. Never train on IDs, reference SQL, annotated difficulty, outcomes, latency or token usage as predictors. Keep variants of the same question together during validation. Evaluate model choice separately from deterministic and refusal paths.

These cues are estimates. Time and comparison words together can describe a comparison between regions during one month. No development example triggered the window cue. A synthetic regression test covers it, but its predictive value remains unknown. The extractor cannot authorize SQL, identify all unsafe questions or estimate model accuracy.
