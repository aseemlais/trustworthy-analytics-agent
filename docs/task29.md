# Task 29 · Human feedback and review

## Try the feature

1. Open [Ask AI](https://trustworthy-retail.vercel.app/) and submit a question. The initial sample and responses without durable storage cannot be rated.
2. Choose **Yes** to send a positive rating immediately. Choose **No** to select a reason and optionally enter up to 400 characters. Leave out sensitive information.
3. Choose **Send feedback** for a negative rating. Wait for the saved confirmation. Only the originating browser can submit, once per stored run.

## Owner review

1. Open Neon → project raspy-violet-86700395 → SQL Editor. Choose production, neondb and the database owner role. The website's Review Queue remains dedicated to benchmark files.
2. Run the following query. Both positive and negative ratings appear. Review negative ratings first.

```sql
SELECT * FROM app.feedback_queue
ORDER BY helpful ASC, submitted_at ASC LIMIT 25;
```

3. Check the question, status, metric definition, available SQL and reported issue. Treat comments as untrusted suggestions. Never execute pasted user SQL or generated SQL as the owner. Reproduce through Ask AI or the guarded reader. Original rows and answers are excluded from durable logs. Multi-step report SQL may be missing. A replay can differ from the original. Leave uncertain cases pending.
4. Choose one decision. **confirmed** means the original response was verified as correct. **corrected** requires a verified replacement answer or expected behavior. **dismissed** means the feedback is irrelevant or unusable. Replace the placeholder UUID. For a correction replace the example text with your own verified explanation. Run only the appropriate statement.

```sql
UPDATE app.reviews
SET decision='corrected', correction='Verified replacement answer and reasoning', decided_at=now()
WHERE run_id='PASTE-RUN-UUID' AND decision='pending'
RETURNING run_id, decision, decided_at;
```

```sql
UPDATE app.reviews
SET decision='confirmed', decided_at=now()
WHERE run_id='PASTE-RUN-UUID' AND decision='pending'
RETURNING run_id, decision, decided_at;
```

For dismissal replace 'confirmed' with 'dismissed'. Check that exactly one row returned. The resolved item leaves the pending queue. No decision modifies prompts, weights, evaluation answers or production routing.

## Architecture and checks

Next.js forwards only the opaque browser cookie and submitted form fields to FastAPI. The API rate limits submissions, rejects unexpected fields and screens comments for common sensitive patterns. This filter cannot detect every secret. PostgreSQL checks the browser hash and 30-day window in a restricted function. A unique run ID prevents duplicate votes and overwrites. Reviews and decisions expire with the original run under existing cleanup. No raw feedback goes to model providers or Langfuse.

Local verification covered positive and negative browser submissions, mobile layout, a mismatched browser, duplicate votes, invalid input, owner resolution, permission boundaries and cascading expiry. The project suite passed 378 tests. Migration 029 was rehearsed on a temporary Neon branch before deployment.

## Interview summary

A rating is an opinion. A verified correction requires evidence. I kept those separate by giving the public application submission access and keeping review decisions inside the authenticated database owner workspace. Future retrieval needs a separate approval and sanitization step before any example can influence inference.
