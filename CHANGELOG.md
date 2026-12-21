# Changelog

Dated entries, newest first. The thing most worth recording is **why a number
changed**, because corpus counts move for both scientific and bookkeeping
reasons and a year later you will not remember which was which.

Vocabulary versions (`config/vocabularies.toml` → `schema_version`) were a 0.x
series during the PhD's early stage; v1.0 is the vocabulary after the first
term. Counts produced under different
vocabulary versions are not comparable.

## Unreleased

### Added
- **Vocabulary v1.0: the vocabulary after the first term of the PhD.** Ends the
  0.x series; minor bumps are now additive, major bumps re-file papers.
  Adds quantum operator learning: new algorithm family
  `Quantum operator learning / neural operators` (QDeepONet, QFNO, quantum
  Fourier networks/layers, neural-operator variants, learned solution
  operators). Tags 8 existing published papers; one of them
  (2605.27408, NVQLS) previously carried no ML tag at all. Bare "operator
  learning" is excluded because 2606.20184 and 2612.13489 use it for circuit
  compilation. The screen now recognises the quantum-qualified forms, and four
  arXiv + three Crossref queries target the topic. Run
  `qpdewatch harvest --full` once to back-fill history for the new queries.

### Changed
- **"New" now means "added to the published corpus since the last harvest"**,
  replacing "first seen within 30 days of the build". It keys on a new tracked
  ledger, `data/listed.json` ({uid: date first published}), maintained by
  `build`, so papers that were already on file but only now pass the screen
  (vocabulary change) or gain an abstract are flagged too. Bootstrapped from
  `first_seen`, so the first build flagged only the 14 papers from the
  2026-12-21 harvest. The weekly job now also commits when only the ledger
  changed.

### Fixed
- **A throttled arXiv no longer destroys a whole run.** `harvest()` caught
  `RateLimited` for its own loop, but `backfill_abstracts()` called
  `fetch_page` directly with no handler, so a 429 aborted `qpdewatch update`
  *after* the harvest and the Crossref pass had done their work and *before*
  the build, the commit and the deploy. The backfill now stops cleanly and the
  run continues. Records it never reached stay queued rather than being marked
  tried-and-failed.
- **The backfill was the thing exhausting the quota.** It can spend one arXiv
  request per queued record on top of the harvest's ~31. It is now skipped
  entirely when *this run's* harvest was refused — distinguished from a stale
  failure by a new `last_attempt` field in `state.json`, which advances on every
  run while `last_harvest` still advances only on a clean one — and the weekly
  job caps it at `--max-lookups 40`.
- `data/favourites.txt` is authoritative after the first visit (see README);
  previously the viewer seeded localStorage only when empty, so editing or
  emptying the file changed nothing for a browser that had already loaded once.

### Changed
- **An abstract is now required for publication.** Screened-in records without
  one are withheld from `corpus.csv` and the viewer rather than shown as stubs
  with title-only tags. They stay in `corpus.jsonl` and the backfill keeps
  retrying, so this is a display decision, not deletion. This supersedes the
  earlier approach of publishing them flagged and excluding them from
  statistics. 300 records were withheld on the first build under this rule.

### Added
- `source_label` on every record, from ordered rules in `config/sources.toml`:
  `arXiv (preprint only)`, `Academia.edu`, `APS`, `Elsevier`, `IOP`, `Springer`,
  `Nature Portfolio`, `AIP`, `IEEE`, `ACM`, `Wiley`, `MDPI` and more. Exposed as
  a viewer facet and a CSV column.

### Fixed
- **Future publication dates.** Crossref's `issued` is often a *planned print
  issue*, so Elsevier records arrived dated 2027-01-01 and sorted above
  everything real. `best_date()` now takes the earliest non-future of
  `published-online`, `issued`, `published-print` and `created`. The 8 affected
  records were repaired in place; `check` treats a future date as an error.

### Vocabulary v0.4
- **Screen recall fix.** `quantum_terms` did not recognise QML, quantum lattice
  Boltzmann, Lindbladian, reservoir-computing or quantum-walk vocabulary, so
  papers using only those names were dropped before they could be tagged — even
  though `[algorithm_families]` has entries for all five. Found by the new test
  suite, not by reading output. Measured effect: core-with-abstract 850 → **984**,
  CFD-facing 253 → **282**. Those 134 papers were being discarded before they
  could be tagged, so every v0.3 and earlier coverage percentage was computed on
  a corpus missing them.

### Added
- `tests/` (31 tests) and `.github/workflows/tests.yml` running on 3.11 and 3.13.
  Entirely offline, so CI cannot fail because arXiv is rate-limiting you.
- `qpdewatch check`: corpus integrity validation. Structural problems are errors
  and fail CI; duplicate DOIs and titles are warnings, since choosing which copy
  to keep is a judgement call.
- The weekly job now fails loudly when arXiv queries failed, instead of staying
  green while collecting nothing.

### Changed
- **Derived outputs are no longer committed.** `data/corpus.csv`, the coverage
  matrices, the scorecard, `docs/index.html` and the figures are gitignored and
  rebuilt by `qpdewatch build`. They were adding ~5 MB to every commit for
  information fully recoverable from `data/corpus.jsonl`. The site is now
  published from the Action's Pages artifact — set Settings → Pages → Source to
  "GitHub Actions".
- Crossref de-duplication now runs *before* the ingest screen, so a terse
  journal record still enriches the arXiv paper it matches.
- Dependencies carry upper bounds.

## 2026-10-19

- Crossref added as a discovery source, not just a citation lookup: +124 core
  papers (21 CFD-facing) from venues arXiv never surfaced.
- `core` / `adjacent` tiers. Adjacent = quantum method, no PDE target; browsable
  but excluded from every statistic.
- Coverage statistics restricted to core papers *with an abstract*. Crossref
  carries one for only ~1/3 of records, and counting untagged papers as "failing
  to address axis X" would depress every percentage for a bibliographic reason.
- `config/seed_dois.toml` for papers no keyword query reaches.
- arXiv client made rate-limit aware: 429/503 aborts the run rather than
  deepening the block, and `state.json` only advances after a clean run.
- Vocabulary v0.3: `[document_types]`, `[problem_settings]`, QML split out of
  the variational family, version moved to a quoted 0.x string.

## 2026-10-15

- Favourites, full author lists, inline TeX rendering in the viewer.
- Vocabulary v0.2: Lindbladian/open-system family; lattice-Boltzmann fix in the
  Boltzmann PDE target. Corpus 700 → 733 screened, 201 → 225 CFD-facing.

## 2026-10-14

- First version: arXiv harvest, Crossref citation enrichment, controlled
  vocabulary tagging, coverage matrices, HTML viewer. Vocabulary v0.1,
  700 screened papers, 201 CFD-facing.
