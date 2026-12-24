# Task 21.1 — Historical routing dataset

Build from the API folder with the approved private benchmark installed. Supply the two complete Task 19.2 batch reports followed by the Task 20.4 routing report.

    uv run --frozen python ml_dataset.py fast.json strong.json routed.json > routing-private.json

Keep the generated file private. The script runs offline. It checks benchmark identity, models, paired report versions, development IDs, attempt sequences and development totals. The routed report supplies only local versus model eligibility. No selected-model outcomes from that run or targeted retries are used as labels.

## Reading the file

Only features.rows in features.columns order belongs in the predictor matrix. The 15 version 1 inputs come from question text. IDs, labels and groups are separate arrays aligned by position. Use groups to keep identical feature vectors in one fold. Check paraphrases and template families separately before cross-validation. Groups do not establish semantic independence.

The strong_only target asks whether only 120B succeeded on this historical pair. Use 1 for strong-only and 0 whenever 20B succeeded. This assumes a preference for 20B on ties. Neither-pass rows retain a null label for analysis. Exclude them from binary fitting and keep them for policy evaluation. Never convert null to zero. First attempts refer to batch attempts, which may include internal repairs. Timeouts and unavailable first attempts are excluded even when later retries succeed.

## Findings and limits

Of 120 development questions, 26 were local and three had interrupted first attempts. The 91 pairs have 84 unique feature vectors. Both passed on 71, only 20B passed on eight, only 120B on nine and neither on three. This yields 88 binary examples, including just nine positives. A classifier predicting 20B everywhere would agree with 79 of 88 labels while missing every observed 120B-only win. Label agreement alone would be misleading.

These historical runs predate the newer semantic checks and routing budget. They support exploration. They cannot establish improvement over 113/120 in Task 20.4B. Compare policies under matched conditions before adoption. The 80 test cases contribute no rows or labels. Previous test results have already been viewed, so a fresh independent set would strengthen final validation.
