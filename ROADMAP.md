# Physical AI Radar roadmap

Updated: 2026-12-30 · Owner: NoteFlowAI maintainer · Review: weekly; monthly source-quality review.

This proposed roadmap prioritizes outcomes. Now / Next / Later is conditional sequencing, not a promise to ship one feature each day.

## Status 2026-12-30

- Latest release: v1.4.1. 2 stars, 19 unique visitors in the last 14 days (GitHub traffic). No reader feedback is recorded (RA-04).
- The 2026-12-30 issue picked 8 items; all 65 planned sources answered. Collection was widened on 2026-12-28 and 29.
- Its first published title carried a card's summary and date (1X). Fixed in the extractor (#307) and in the issue (#308).
- Claim extraction exists (`pairadar/claims.py`); the 30-claim review of RA-01 has no recorded result.
- A model shortlist runs beside the rules until 2027-01-05 and publishes nothing.
- The sections below this one were not re-reviewed today; their dates say when they were.

**Next quarter:** quality before more sources. Do the RA-01 review of 30 claims and record the errors found. Decide from the shadow records whether the model shortlist picks better than the rules (RA-02). After 2027-01-27, drop sources that gave nothing. Then ask three practitioners to try an issue (RA-04).

**Order set 2026-12-30, from the user's side:** first, give every item on the Chinese pages a one-line Chinese summary of what happened (RA-03); the Chinese weekly page quotes the English originals today. Started 2026-12-31: daily and weekly pages show a drafted line from the next notes run; the front page and the site page do not yet. Then ask three readers to try an issue (RA-04). The invitation is a public or direct message and needs the owner's approval before it is sent.

Later candidate, not verified: notice when a paper whose figures were published gets a new arXiv version, and show a dated correction (RA-01). One such revision was found by hand on 2026-12-30.

## User and outcome

A practitioner quickly identifies **what changed in Physical AI, why the evidence matters, and which original source deserves attention**.

Radar owns collection, provenance, freshness, selection and clear multilingual presentation. Course production, generic coding-agent orchestration and robot simulation have separate owners.

## Current baseline

Reviewed `fac4451` / v1.3.0. Daily collection, source classification, freshness, deduplication, source-linked claims and ZH/EN/JA presentation exist. Recent source corrections demonstrate why evidence checks matter.

The repository also contains a general multi-repository development/release controller. That is useful operational code but a different product boundary. Extract it incrementally after preserving receipts and release gates.

## External evidence and positioning — reviewed 2026-09-29

[Hugging Face Paper Pages](https://huggingface.co/docs/hub/paper-pages) already connects papers with models, datasets, demos and discussion. [Google's helpful-content guidance](https://developers.google.com/search/docs/fundamentals/creating-helpful-content?hl=en) emphasizes original analysis and substantial value beyond rewriting sources. A translated link digest alone has a weak reason for repeat use.

Test a narrower editorial promise: explain what evidence changed, what remains uncertain, and what a practitioner can reproduce or decide next. Mark author/vendor claims separately from independently checked results; never imply that editorial review reproduced an experiment. Existing provenance and deduplication are foundations, not missing features to rebuild.

For RA-01/RA-02, compare a saved issue with reading the linked primary sources or HF paper pages directly. Within 30 days, ask three practitioners to find an actionable development; record time, relevance and any misleading summary. Keep sparse high-quality issues, corrections and updates valid. If readers gain no decision value, narrow the topic/source set before adding feeds or increasing output.

## Now

| ID | Outcome | Acceptance evidence |
| --- | --- | --- |
| RA-01 | A reader can verify every highlighted numeric claim | Review a sample of 30 recent claims against original sources, including date, unit, population and study limitations. Fix confirmed errors with dated correction records. Reuse extraction/provenance checks; report unsupported claims instead of inferring precision. |
| RA-02 | Daily issues maximize relevance rather than item count | Align public copy and selection rules around a quality threshold and up to the configured maximum. A sparse day may have fewer items with a visible explanation. Verify freshness, topic diversity and 30-day duplicate behavior on saved inputs. |
| RA-03 | Three languages convey the same evidence | Maintain a small terminology/claim corpus; preserve numbers, citations, uncertainty and category labels across ZH/EN/JA. Compare generated pages, URLs and feeds from the same issue snapshot. |

## Next

| ID | Outcome | Entry and exit gates |
| --- | --- | --- |
| RA-04 | Returning readers can find a useful development | Obtain consented feedback from three practitioners; baseline time to locate a relevant source and reasons an item was unhelpful. Add filters/history only when these observations identify a missing journey. |
| RA-05 | Radar can run independently of the portfolio Agent | Move generic scheduling, engine calls and release state to a private controller using a reviewed adapter boundary. Radar retains its CLI/domain tests. Verify identical issue outputs and no duplicate publication during a rollback rehearsal. |

## Later

More sources and trend analytics need demonstrable incremental relevance and manageable maintenance. Avoid unlimited aggregation, speculative rankings and growth measured only by daily item count.

## Measures and decisions

- Track sampled claim accuracy, correction turnaround, original-source coverage, stale/duplicate rate and source availability.
- Baseline returning readership and useful-source discoveries; do not equate page views with research value.
- Treat a correction as quality work. Investigate recurrent claim errors before broadening source coverage.
- Preserve saved source dates and evidence; do not silently rewrite historical claims.

## Delivery policy

Shared local CI tools use the documented [process lifecycle](docs/local-ci-process-lifecycle.md).
Keep bounded isolation and exact consumer pins when adopting provider repairs.

Each task references a milestone ID, reader problem, source/reproduction evidence and an observable acceptance condition. Keep one active product milestone. A bug fix, quality correction or justified no-change outcome is valid.

The controller's roadmap integration binds new work to Now milestones and supports independently reviewed no-change decisions. Source and replay tests accompany that controller change; operational deployment and observation are tracked separately in the private control repository.
