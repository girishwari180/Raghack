# Hackathon evaluation report

## Execution status

The React/Vite production build passed. Python syntax compilation passed, and `extract_chunks()` was run against the supplied PDF: it extracted all 28 pages into 114 chunks. Retrieval, answer generation, and citation correctness for the ten queries are still pending because the local Gemini API key is unavailable and the embedding runtime did not finish loading reliably. No answer is claimed as passed. Run the queries through the UI after setup and record the observed answer, retrieved passage, section, and PDF page below.

| # | Official query | Answer verified | Retrieval and citation verified | Notes |
|---|---|---|---|---|
| 1 | Minimum attendance for promotion and semester-end exam | Pending | Pending | |
| 2 | 78% attendance, medical emergency, exam eligibility, action, attendance marks | Pending | Pending | |
| 3 | College of Engineering evaluation split and pass requirements | Pending | Pending | |
| 4 | Grade/point for 72%; relative grading condition | Pending | Pending | |
| 5 | First Class with Distinction and supplementary exam impact | Pending | Pending | |
| 6 | Betterment eligibility and Honors impact | Pending | Pending | |
| 7 | Maximum regular and summer-term credits | Pending | Pending | |
| 8 | Minor versus Double Major additional credits | Pending | Pending | |
| 9 | Unauthorised material copying and impersonation penalties | Pending | Pending | |
| 10 | Branch change eligibility and effective semester | Pending | Pending | |

## Additional cases to verify

Unseen and ambiguous questions, unrelated topics, missing evidence, a query requiring multiple sections, Gemini timeouts, unavailable PDF, and a fresh index rebuild remain pending. Verify citations against the actual PDF page, not only the generated prose.
