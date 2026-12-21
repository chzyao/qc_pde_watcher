"""Command line interface.

    python -m qpdewatch update            # the weekly job: harvest, enrich, build
    python -m qpdewatch update --full     # ignore the incremental cutoff
    python -m qpdewatch build             # re-tag and rebuild outputs, no network
    python -m qpdewatch harvest --since 2026-01-01
    python -m qpdewatch enrich --max-requests 200
    python -m qpdewatch stats
"""
from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta

from . import (check as check_mod, coverage, discover as discover_mod, enrich as enrich_mod,
               harvest as harvest_mod, site, store, tag)
from .config import DATA_DIR, DOCS_DIR, load_queries, load_vocabularies

OVERLAP_DAYS = 10  # re-check a window before the last run, so nothing slips through


def _cutoff(state: dict, full: bool) -> str | None:
    if full or "last_harvest" not in state:
        return None
    last = datetime.fromisoformat(state["last_harvest"]).date()
    return (last - timedelta(days=OVERLAP_DAYS)).isoformat()


def do_harvest(args) -> dict:
    corpus = store.load_corpus()
    state = store.load_state()
    since = args.since or _cutoff(state, args.full)
    print(f"harvesting (since={since or 'beginning of time'}), {len(corpus)} already on file")
    queries = load_queries()
    found, failed = harvest_mod.harvest(queries, since=since, max_pages=args.max_pages)
    n_new, n_upd = store.merge(corpus, found)
    store.save_corpus(corpus)
    # Only advance the cutoff on a clean run, so a throttled run is retried in full
    # next time instead of silently leaving a hole in the record.
    if not failed:
        state["last_harvest"] = date.today().isoformat()
    # last_attempt advances every run, pass or fail; last_harvest only on a
    # clean one. The pair is what distinguishes "arXiv refused us just now"
    # from "arXiv refused us last week and may well have recovered since".
    state["last_attempt"] = date.today().isoformat()
    state["n_records"] = len(corpus)
    state["last_failed_queries"] = failed
    store.save_state(state)
    print(f"  {len(found)} records seen, {n_new} new, {n_upd} updated, {len(corpus)} total")
    return corpus


def do_enrich(args, corpus: dict | None = None) -> dict:
    corpus = corpus if corpus is not None else store.load_corpus()
    enrich_mod.enrich(corpus, max_requests=args.max_requests, refresh_days=args.refresh_days)
    store.save_corpus(corpus)
    return corpus


def do_discover(args, corpus: dict | None = None) -> dict:
    corpus = corpus if corpus is not None else store.load_corpus()
    vocab = load_vocabularies()
    discover_mod.discover(corpus, vocab, rows=args.rows, from_date=args.from_date)
    # The backfill is the heaviest arXiv consumer in the pipeline — up to
    # max_lookups requests on top of the harvest's ~31. If the harvest has just
    # been refused, arXiv's quota is already gone and every backfill request
    # would be a wasted attempt that deepens the block.
    state = store.load_state()
    throttled_now = (bool(state.get("last_failed_queries"))
                     and state.get("last_attempt") == date.today().isoformat())
    if args.no_backfill:
        pass
    elif throttled_now:
        print("  abstract backfill skipped: arXiv refused this run's harvest")
    else:
        discover_mod.backfill_abstracts(corpus, vocab, max_lookups=args.max_lookups)
    store.save_corpus(corpus)
    return corpus


def do_build(args, corpus: dict | None = None) -> None:
    corpus = corpus if corpus is not None else store.load_corpus()
    vocab = load_vocabularies()
    rows = tag.build_rows(corpus, vocab,
                          require_abstract=not args.include_abstractless)
    if not rows:
        raise SystemExit("no records survived the screen — check config/vocabularies.toml")
    csv_path = tag.write_csv(rows)
    tables = coverage.write_tables(rows, vocab)
    # An --include-abstractless preview must not stamp the ledger, or those
    # papers would never count as new once their abstract actually arrives.
    listed = (store.load_listed() if args.include_abstractless
              else store.update_listed(rows))
    html = site.build(rows, vocab, listed=listed)
    core = coverage.statistical_rows(rows)
    n_adj = sum(1 for r in rows if r["tier"] == "adjacent")
    n_cfd = sum(1 for r in core if r["cfd_facing"])
    pending = tag.pending_abstract(corpus, vocab)
    print(f"  {len(rows)} published rows: {len(core)} core ({n_cfd} CFD-facing), "
          f"{n_adj} adjacent")
    if pending and not args.include_abstractless:
        print(f"  {len(pending)} record(s) withheld pending an abstract "
              f"(kept in the corpus; `qpdewatch discover` retries them)")
    print(f"  -> {csv_path.name}, "
          f"{', '.join(p.name for p in tables)}, {html.relative_to(html.parent.parent)}")
    if not args.no_figures:
        try:
            figs = coverage.write_figures(rows, vocab)
            print(f"  figures -> {', '.join(p.name for p in figs)}")
        except ImportError:
            print("  figures skipped (matplotlib not installed)")


def do_check(_args) -> None:
    corpus = store.load_corpus()
    for k, v in check_mod.summarise(corpus).items():
        print(f"  {k:18s} {v}")
    errors, warnings = check_mod.problems(corpus)
    for label, lines in (("warning", warnings), ("ERROR", errors)):
        if lines:
            print(f"\n{len(lines)} {label}(s):")
            for line in lines[:25]:
                print(f"  {label[0]}! {line}")
            if len(lines) > 25:
                print(f"  ... and {len(lines) - 25} more")
    if errors:
        raise SystemExit(1)
    print("\ncorpus OK" + (" (with warnings)" if warnings else ""))


def do_stats(_args) -> None:
    corpus = store.load_corpus()
    vocab = load_vocabularies()
    # Always the published view: `stats` has no --include-abstractless flag, and
    # the withheld queue is reported separately below.
    rows = tag.build_rows(corpus, vocab)
    cfd = [r for r in rows if r["cfd_facing"]]
    print(f"records on file : {len(corpus)}")
    print(f"published rows  : {len(rows)}")
    print(f"CFD-facing      : {len(cfd)}")
    print(f"crossref matched: {sum(1 for r in rows if r['citations_crossref'] is not None)}")
    print(f"pending abstract: {len(tag.pending_abstract(corpus, vocab))}")
    # Compact: this goes into the GitHub step summary every week, and the raw
    # state dict spills 31 query strings into it.
    state = store.load_state()
    failed = state.get("last_failed_queries", [])
    print(f"last harvest    : {state.get('last_harvest', 'never')}"
          + (f"  ({len(failed)} queries failed)" if failed else ""))
    print("\nby year (CFD-facing):")
    years: dict[int, int] = {}
    for r in cfd:
        years[r["year"]] = years.get(r["year"], 0) + 1
    for y in sorted(years):
        print(f"  {y}  {'#' * years[y]} {years[y]}")


def build_parser() -> argparse.ArgumentParser:
    """Construct the CLI parser.

    Separate from main() so tests can enumerate the real subcommand list rather
    than a hand-maintained copy of it — a list that drifts is how an untested
    subcommand slips through.
    """
    ap = argparse.ArgumentParser(prog="qpdewatch", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add_harvest_args(p):
        p.add_argument("--since", help="ISO date; only page back this far")
        p.add_argument("--full", action="store_true", help="ignore the incremental cutoff")
        p.add_argument("--max-pages", type=int, default=2, help="pages of 200 per query")

    def add_enrich_args(p):
        p.add_argument("--max-requests", type=int, default=400)
        p.add_argument("--refresh-days", type=int, default=90)

    def add_build_args(p):
        p.add_argument("--no-figures", action="store_true")
        p.add_argument("--include-abstractless", action="store_true",
                       help="publish records that still have no abstract")

    def add_discover_args(p):
        p.add_argument("--rows", type=int, default=100, help="Crossref hits per query")
        p.add_argument("--from-date", default="2015-01-01")
        p.add_argument("--max-lookups", type=int, default=150,
                       help="arXiv abstract backfills per run (3 s each)")
        p.add_argument("--no-backfill", action="store_true")

    p = sub.add_parser("harvest", help="fetch new arXiv records"); add_harvest_args(p)
    p = sub.add_parser("discover", help="find journal-only papers via Crossref")
    add_discover_args(p)
    p = sub.add_parser("enrich", help="fill in Crossref citation counts"); add_enrich_args(p)
    p = sub.add_parser("build", help="re-tag and regenerate outputs (no network)")
    add_build_args(p)
    p = sub.add_parser("update", help="harvest + discover + enrich + build")
    add_harvest_args(p); add_discover_args(p); add_enrich_args(p); add_build_args(p)
    sub.add_parser("check", help="validate corpus integrity (exits 1 on problems)")
    sub.add_parser("stats", help="summarise what is on file")
    return ap


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    DOCS_DIR.mkdir(parents=True, exist_ok=True)

    if args.cmd == "harvest":
        do_harvest(args)
    elif args.cmd == "discover":
        do_discover(args)
    elif args.cmd == "enrich":
        do_enrich(args)
    elif args.cmd == "build":
        do_build(args)
    elif args.cmd == "update":
        corpus = do_harvest(args)
        corpus = do_discover(args, corpus)
        corpus = do_enrich(args, corpus)
        do_build(args, corpus)
    elif args.cmd == "check":
        do_check(args)
    elif args.cmd == "stats":
        do_stats(args)


if __name__ == "__main__":
    main()
