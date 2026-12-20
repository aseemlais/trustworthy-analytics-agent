# Task 14.2 — Owner review of the first 40 cases

The owner approved all 24 development references and all 16 held-out references. No cases remain pending. The development export originally contained 22 approvals, one correction request and one skipped case. The owner subsequently confirmed that q020 and q021 should both remain out of scope. Weather and payroll are unavailable in the retail dataset. Neither question should trigger SQL.

The review used the two version 1 packs identified in web/app/review/manifest.json. Reconciliation checked the supplied digests against the original files, matched the IDs in each split, rejected duplicates and confirmed coverage. The duplicate development submission was counted once. The final test submission covered q025 through q040. Private decision files stay outside the repository.

Only verified_by_human changed in the benchmark entries. All questions, reference SQL, expected results, splits and scoring rules are unchanged. The Evaluations page shows owner approval for this benchmark. Review Queue still opens a blank local worksheet. Use Restore with the matching final decision export to display the completed review.

## Interpreting results

Owner approval means the expected behavior was reviewed. The original live run still passed 37 of 40 first attempts (92.5%). Two unavailable cases passed on retry. The remaining miss, q030, remains a failure. Historical reports retain their review state at run time. No new model evaluation was performed.

## Next step

Investigate why 21 of the 26 answerable references differ on fresh local data even though all 26 reproduced on the checked Neon snapshot. Compare the generator version, dependencies, seed and table contents before extending the benchmark to 200 cases.
