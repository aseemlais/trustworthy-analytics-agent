# Task 29.3 · Selective return-delay memory

## Try it in Ask AI

1. Ask “Count returns received more than 13 days after the original order.”
2. Open **Why this route?** The fast step should include **Used approved return-delay example**. In Control Room, look for **Return delay example** before the provider step.
3. Inspect the SQL. Count return records, join to orders through order items and check that the return date minus the order date is strictly greater than 13 days. The demonstration uses six days. The answer must follow the user's threshold.
4. Try “How many distinct orders had returns over 10 days after the order date?” The example should be absent because this counts orders rather than return records.

## Decision and evidence

In the owner's Task 29.2 synthetic comparison, GPT-OSS-20B passed one of four return-delay questions without the example and four of four with it. All four returned-value questions passed in both conditions. The cancellation example recovered one case. Only the delay pattern had repeated gains across the two small pilots. These results describe targeted questions and do not estimate production accuracy.

## How it works

The usual router still selects the model. The server adds one fixed, SQL-validated demonstration only on the Groq fast route with GPT-OSS-20B and an approved setting. A narrow English matcher requires a return count, one numeric day threshold and a purchase or order date. Unrecognized phrasing, extra filters and grouped questions keep the normal prompt. Strong-model retries and Gemini fallback build fresh prompts. The optional example is limited to 420 ASCII bytes. If it fails SQL validation or exceeds the size limit, planning continues without it.

The route and trace indicate prompt use, not correctness. Every generated query still passes through the SQL guard and read-only executor. No extra model request, feedback lookup or database migration is required.

## Owner workflow

Review feedback in Neon using the [Task 29 procedure](task29.md). A corrected decision by itself never updates the prompt. The owner separately approves a synthetic pattern after reviewing the evidence. Version 1 supports only the return-delay example. No user comments, review IDs, corrections or result rows enter this memory. The setting remains in effect independently of feedback expiry.

In Render, open the analytics API service, choose Environment and edit ROUTER_MEMORY. Save and deploy. Set it to off to disable, or return_delay_v1 to enable. Missing and unknown settings default to off. Verify the startup log for the selector and repeat the examples above. Changing the fast model disables the selector unless it is openai/gpt-oss-20b.

## Interview explanation

I used human review to decide which examples could be reused. The router picks a model first. For matching delay questions, the planner sees one approved example of PostgreSQL date subtraction. The model still has to select the correct threshold and comparison. The owner can switch the example off without changing code or retraining the model.
