# Task 19.4 — Evaluation dashboard

Open [Evaluations](https://trustworthy-retail.vercel.app/evaluations). The dashboard is a saved benchmark snapshot. Asking questions in the app does not change it.

## Model comparison

Select all 200 cases, 120 development cases or 80 held-out cases. Switch between first attempts and the latest recorded outcome after recovery. Each view counts one outcome per case. Token totals and latency describe those outcomes only. Failure counts distinguish wrong results, unexpected classifications, errors, timeouts and unavailable responses. Difficulty includes locally handled questions.

| Agent configuration | First | Latest | Latest mean | Latest tokens |
|---|---:|---:|---:|---:|
| Groq GPT-OSS 120B | 175 | 177 | 1.44 s | 164,932 |
| Groq GPT-OSS 20B | 169 | 170 | 1.21 s | 157,512 |
| Google Gemini 3.1 Flash Lite | 150 | 154 | 3.25 s | 149,808 |
| NVIDIA Nemotron 3.5 Super VL | 145 | 154 | 12.56 s | 157,990 |

NVIDIA remains a historical comparison. These runs predate the reliability changes.

## SQL robustness

The offline replay compared 170 selected development passes across seven datasets. All-dataset matches rose from 149 to 164 after local routing and arithmetic repairs. Six plans still differed on inactive groups. This is separate from the live accuracy scores. No new inference was performed.

## Earlier reports and import

Use the third tab for the earlier 40- and 200-case reports and the existing single-report JSON importer. The four-model comparison is built separately from verified, matched version 1 reports. Only aggregates go into models.json. Keep private source files outside the repository.

To regenerate from api with the approved private benchmark installed, run the following and inspect the output before replacing the snapshot.

    uv run --frozen python publish_models.py checks.csv groq120.json groq20.json gemini.json nvidia.json > /tmp/models.json
