# Task 26.3 • Grounded reporting

Both owner-run Task 26.2 checks matched the CSV reference. The live planner selected net revenue, decline and three stores with 915 tokens. Execution took 4,541.8 ms for the scripted run and 3,045.7 ms for the Groq-assisted run. Those times exclude planning and session startup. One run each cannot establish a speed advantage.

## Read the report

Open South-November-2026.html in a browser or use the two-page PDF. The HTML works offline. On a narrow screen, scroll the tables sideways. Choose Print, A4, 100% scale and disable browser headers and footers for a fresh PDF.

## Rebuild from the extracted api directory

    uv run --frozen --no-dev --extra mcp python task263.py

The default uses the verified CSV snapshot and requires no credentials. The script writes South-November-2026.html in the working directory. To repeat the four guarded reads and compare every source amount to the snapshot, use

    uv run --frozen --no-dev --extra mcp python task263.py --reader

Use RETAIL_READER_DATABASE_URL or enter the reader URL privately. Neither command calls a model. A validation failure stops generation. An earlier file may still exist, so check for PASS before using it.

## Scope

The report is specific to October and November 2026 and the fixed synthetic snapshot. The generator verifies the snapshot digest and reconciles both financial breakdowns, category totals and store totals before rendering. A new snapshot requires new validation and editorial review. The report describes financial contributors. Operational explanations require additional records. No production route or benchmark changed.
