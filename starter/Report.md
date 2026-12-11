# UdaciScan Report

## 1. Overview

UdaciScan retrieves PubMed abstracts from a local Chroma store (about 1,500 chunks) and scores retrieval confidence. If confidence falls below τ, it fetches live PubMed records, upserts them and re-queries. It then reranks the documents, extracts candidate drugs with an LLM under entity and PMID validation, scores them deterministically and writes a cited brief (JSON and Markdown). Every step is logged to `runs/trace_<timestamp>.jsonl`.

## 2. Confidence threshold (τ)

I ran `estimate_tau()` from `retrieval_tools.py` on a mixed query set: "Parkinson's disease" as the in-domain query and "Ehlers-Danlos" as the out-of-domain query. In-domain confidence averaged 0.688 (minimum 0.665) and out-of-domain confidence averaged 0.626 (maximum 0.655). The tool suggested τ ≈ 0.659, which I use in `config.yaml`. This is a reasonable operating point because it falls in the narrow gap between the lowest in-domain score and the highest out-of-domain score, so it separates the two observed classes. The margin is only about 0.005 to 0.01, and the sample is one query per class, so τ is a starting point rather than a calibrated threshold. The trade-off is precision versus recall for the fallback. A higher τ triggers live PubMed fetches more often, which improves recall at the cost of latency and API calls. A lower τ trusts the local store more and risks answering from weak evidence on out-of-domain queries.

## 3. Scoring

`score_from_features` (`scoring.py`) is pure and deterministic, with no LLM calls and no randomness. All weights come from `config.yaml`.

| Config key | Values |
|---|---|
| `evidence_weights` | phase-3 1.0, phase-2 0.7, phase-1 0.4, preclinical 0.2 |
| `model_weights` | human 1.0, animal 0.6, in_vitro 0.3 |
| `outcome_weights` | benefit 1.0, mixed 0.5, no_effect 0.1, harm -0.5 |
| `weights` (blend) | tier 0.30, quality 0.25, mechanism 0.20, volume 0.15, confidence 0.10 |
| `bonus` | +0.2 for human benefit at phase-2 or higher |

- **tier:** the normalized evidence-tier weight.
- **quality:** model weight × outcome weight per context, averaged over the candidate's contexts. All three tables are min-max normalized to [0, 1], so harm contributes 0 and does not go negative.
- **mechanism:** distinct mechanism terms, saturating at 5.
- **volume:** `log1p(#PMIDs) / log1p(10)`, so returns diminish.
- **confidence:** the extractor's confidence, clamped to [0, 1].
- **Blend:** a weighted average divided by the sum of the weights, so the base score lies in [0, 1]. The bonus is added afterwards, then the result is clamped to [0, 1] and rounded to 6 decimals.
- **Tie-breaking:** score, then number of supporting PMIDs, then drug name (A–Z), so ordering never depends on input order.

## 4. Results (τ = 0.659)

| Disease | Retrieval confidence | Fallback | Candidates in brief | Top candidate (score) |
|---|---|---|---|---|
| Parkinson's disease | 0.676 | not triggered | 1 | Metformin (0.841) |
| NASH | 0.693 | not triggered | 4 | Disulfiram (0.213) |
| Glioblastoma | 0.685 | not triggered | 4 | Metformin (0.426) |

Briefs are saved as `outputs/brief_<Disease>.json` and `outputs/brief_<Disease>.md`.

## 5. Guardrails

- Only single substances and fixed-dose combinations pass the entity filter. Classes, delivery systems and devices are rejected.
- Candidate and context PMIDs are filtered against the retrieved cache during extraction.
- Before saving, `_validate_and_save` re-checks every citation and rejects the brief with an error if any PMID is outside the cache. The outcome is logged as `citation_guardrail`.

| Disease | Citations verified | Rejected |
|---|---|---|
| Parkinson's disease | 1 | 0 |
| NASH | 4 | 0 |
| Glioblastoma | 5 | 0 |

## 6. Fallback demonstration

**NASH (forced fallback):** I ran `python run_udaciscan.py --tau 0.9 NASH` (trace: `runs/FALLBACK_NASH_tau0.9.jsonl`). The system fetched and added 25 PubMed records, but confidence remained 0.6928 and the new records did not enter the top 12. This confirms the fallback and upsert path ran, but did not improve this query's retrieved results.

**Cystic Fibrosis (out-of-domain retrieval test):** I exercised the agent's actual `_retrieve_and_augment()` method against an isolated Chroma database using the configured `tau = 0.659`, `k = 12`, `live_fetch_n = 25` and `max_attempts = 1`. Initial confidence was 0.6323, below the threshold. The live fetch added 25 records; after re-querying, confidence rose to 0.6538, an improvement of 0.0215. Nine live PubMed records appeared in the resulting top 12. The final confidence remained 0.0052 below the threshold because only one attempt was configured.

The CF trace is saved as `runs/FALLBACK_CF_retrieval_only.jsonl`. It records the four observed retrieval, evaluation, live-fetch and re-query steps; it is a retrieval-only trace, not a complete end-to-end disease run. The experiment used an isolated database and did not modify the production Chroma store.

These tests show that live retrieval can improve the retrieved evidence, but does not guarantee that the confidence threshold will be reached or that the retrieved documents are clinically relevant.

## 7. Limitations

- **Not medical advice.** Briefs are research hypotheses. They do not establish efficacy or safety and are no substitute for clinical judgment.
- **Abstracts only.** Evidence comes from abstracts and chunks, not full texts. Some chunks have no title or begin mid-sentence, so some citation titles read "PubMed record <PMID>".
- **LLM-extracted tiers and contexts.** These are judged from abstracts and can be wrong.
- **Run-to-run variance.** Extraction is nondeterministic. Parkinson's disease scored Metformin 0.20 (preclinical) in one run and 0.84 (phase-2) in another with identical inputs, and an earlier run returned class-like entries ("Antidiabetic drugs", "Benzothiazoles") that the entity filter let through. Scoring is deterministic, but its inputs are not.
- **Weak grounding in places.** For Glioblastoma, Disulfiram is supported only by a non-coding-RNA review. Some rationales are generic (for example, Niclosamide ethanolamine, "It is used for clinical applications").
- **Tied scores.** Sparse contexts produce ties (for example, two NASH candidates at 0.21336), which the deterministic tie-break resolves rather than the evidence.
- **Small candidate counts.** Parkinson's disease yields one candidate.
- **τ is lightly calibrated.** It rests on one in-domain and one out-of-domain query.
