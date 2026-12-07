"""Command-line interface for semval."""

import argparse
import logging
import typing
from datetime import date
from pathlib import Path
from typing import Any

from semval.review.labels import DEFAULT_LABELLER, DEFAULT_LABELS_DIR
from semval.sampling.sample import DEFAULT_RAW_DIR, DEFAULT_SAMPLES_DIR
from semval.sources import (
    EXCLUDED_SOURCE_TYPES,
    JURISDICTION_OPEN_SCOPES,
    JURISDICTION_OVERRIDE_BASIS,
    OPEN_SCOPES,
    OVERRIDE_EXCLUDED_ACCESS_METHODS,
    PERIODS,
    V0_COUNTRIES,
    RestrictionScope,
    Source,
    coverage_matrix,
    load_sources,
)
from semval.tagging.fewshot import DEFAULT_FEWSHOT_PATH
from semval.tagging.label_examples import DEFAULT_LOCAL_PATH as DEFAULT_LOCAL_FEWSHOT_PATH
from semval.tagging.runfiles import DEFAULT_RUNS_DIR

DEFAULT_SOURCES = Path("data/sources/sources.yaml")
DEFAULT_OUT = Path("docs/research/coverage.md")
_TRI_FIELDS = ("llm_api_allowed", "per_text_publish_allowed", "tdm_opt_out")


Matrix = dict[str, dict[str, list[str]]]


def _codes(items: typing.Iterable[str]) -> str:
    """Comma-separated code list in the order given, e.g. "`a`, `b`"."""
    return ", ".join(f"`{i}`" for i in items) or "none"


def _ordered(scopes: typing.AbstractSet[str]) -> list[str]:
    """Scopes in their RestrictionScope declaration order."""
    return [s for s in typing.get_args(RestrictionScope) if s in scopes]


def _excluded_types_note() -> str:
    return (
        f"Source types out of scope for v0 ({_codes(sorted(EXCLUDED_SOURCE_TYPES))}, setting "
        "`EXCLUDED_SOURCE_TYPES`) are left out of both tables; they stay in the registry."
    )


def _free_note() -> str:
    return (
        "Cells show the number of usable (free or free-registration) sources per period. "
        + _excluded_types_note()
    )


def _open_note() -> str:
    """Explanation of the open table, built from the settings in semval.sources."""
    open_known = OPEN_SCOPES - {"unknown"}
    closed = set(typing.get_args(RestrictionScope)) - OPEN_SCOPES
    parts = [
        "As above, minus sources whose restriction scope excludes them.",
        f"Open scopes (setting `OPEN_SCOPES`): {_codes(_ordered(open_known))}.",
    ]
    if "unknown" in OPEN_SCOPES:
        parts.append(
            "`unknown` counts as open but is unverified; such sources are listed under "
            "open questions."
        )
    parts.append(f"Excluding scopes: {_codes(_ordered(closed))}.")
    for country, scopes in JURISDICTION_OPEN_SCOPES.items():
        basis = JURISDICTION_OVERRIDE_BASIS.get(country)
        parts.append(
            f"Jurisdiction override (setting `JURISDICTION_OPEN_SCOPES`): in {country}, "
            f"{_codes(_ordered(scopes))} also count as open"
            + (f" under {basis}" if basis else "")
            + "."
        )
    if JURISDICTION_OPEN_SCOPES and OVERRIDE_EXCLUDED_ACCESS_METHODS:
        parts.append(
            "Overrides do not apply to sources accessed via "
            f"{_codes(sorted(OVERRIDE_EXCLUDED_ACCESS_METHODS))} "
            "(setting `OVERRIDE_EXCLUDED_ACCESS_METHODS`)."
        )
    parts.append(_excluded_types_note())
    return " ".join(parts)


def _table(matrix: Matrix) -> list[str]:
    labels = [label for label, _, _ in PERIODS]
    lines = ["| Country | " + " | ".join(labels) + " |", "|---|" + "---|" * len(labels)]
    for country, row in matrix.items():
        lines.append(f"| {country} | " + " | ".join(str(len(row[lb])) for lb in labels) + " |")
    return lines


def _open_questions(sources: list[Source]) -> list[str]:
    items = []
    for s in sources:
        unknown = [f for f in _TRI_FIELDS if getattr(s, f) == "unknown"]
        if s.restriction_scope == "unknown":
            unknown.append("restriction_scope")
        if unknown:
            items.append(f"- {s.id}: {', '.join(unknown)}")
    return items or ["None."]


def render_coverage_md(
    sources: list[Source],
    current_year: int,
    sources_path: str = DEFAULT_SOURCES.as_posix(),
) -> str:
    matrix = coverage_matrix(sources, V0_COUNTRIES, current_year)
    open_matrix = coverage_matrix(sources, V0_COUNTRIES, current_year, open_only=True)
    lines = [
        "# Source coverage",
        "",
        f"Generated from {sources_path}",
        "",
        "## Usable (free access)",
        "",
        _free_note(),
        "",
        *_table(matrix),
        "",
        "## Usable and not opted out",
        "",
        _open_note(),
        "",
        *_table(open_matrix),
        "",
        "## Open questions",
        "",
        *_open_questions(sources),
    ]
    return "\n".join(lines) + "\n"


def _coverage(args: argparse.Namespace) -> int:
    sources = load_sources(args.sources)
    md = render_coverage_md(sources, args.year, args.sources.as_posix())
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(md, encoding="utf-8")
    return 0


def _sample(args: argparse.Namespace) -> int:
    from semval.sampling.adapters import adapters_for
    from semval.sampling.fetch import PoliteFetcher
    from semval.sampling.sample import collect_sample, sources_for_countries

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    registry = load_sources(args.sources)
    source_ids = args.source or sources_for_countries(
        args.countries, registry, adapters_for(registry)
    )
    manifest = collect_sample(
        source_ids,
        args.per_country,
        args.since,
        args.until,
        name=args.name,
        registry_path=args.sources,
        fetcher=PoliteFetcher(max_requests=args.max_requests),
    )
    for sid, counts in manifest.stats.items():
        print(f"{sid}: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    countries = sorted({d.country for d in manifest.documents})
    for c in countries:
        print(f"{c}: {sum(d.country == c for d in manifest.documents)} documents")
    print(f"requests: {manifest.requests}")
    if manifest.stopped_early:
        print(f"stopped early: {manifest.stopped_early}")
    return 0


def _index_backfill(args: argparse.Namespace) -> int:
    from semval.sampling.index import UrlIndex, backfill

    with UrlIndex(args.index) as index:
        counts = backfill(
            index, cache_dir=args.cache_dir, raw_dir=args.raw_dir, samples_dir=args.samples_dir
        )
    for key, n in counts.items():
        print(f"{key}: {n}")
    print(f"index: {args.index}")
    return 0


def _index_reset(args: argparse.Namespace) -> int:
    """Rows of a source back to PENDING for a re-parse; only those whose page is cached and
    not an archived capture, so that the next ``pool collect`` reads them with no request."""
    from semval.sampling.fetch import PoliteFetcher
    from semval.sampling.index import FetchStatus, UrlIndex, UrlRecord

    fetcher = PoliteFetcher(cache_dir=args.cache_dir)  # read from its cache only: no request
    left: list[str] = []

    def cached(row: UrlRecord) -> bool:
        if not row.archived and not row.alias_of and fetcher.cached(row.url) is not None:
            return True
        left.append(row.canonical)
        return False

    statuses = [FetchStatus(s) for s in args.status]
    if FetchStatus.OK in statuses and not args.include_ok:
        args.parser.error("--status ok needs --include-ok (held documents are parsed again)")
    with UrlIndex(args.index) as index:
        done = index.reset(args.source, statuses, since=args.since, until=args.until,
                           keep=cached, include_ok=args.include_ok)  # fmt: skip
    print(f"{args.source} ({', '.join(statuses)}): reset to pending: {len(done)}")
    print(f"left (page not cached, archived, or an alias): {len(left)}")
    print(f"index: {args.index}")
    return 0


_DEPTH_METHODS = ("sitemap", "listing", "paged", "wayback", "commoncrawl")


def _depth_methods(text: str) -> list[str]:
    """One --methods argument: a method or a comma-separated list of them."""
    names = [m.strip() for m in text.split(",") if m.strip()]
    bad = [m for m in names if m not in _DEPTH_METHODS]
    if bad or not names:
        raise argparse.ArgumentTypeError(
            f"unknown method(s) {bad or text!r}; choose from {', '.join(_DEPTH_METHODS)}"
        )
    return names


def _positive_int(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError(f"must be at least 1: {text}")
    return value


def _archive_auth() -> Any:
    """The Internet Archive keys from the environment (``ArchiveAuth``), or None. Says only
    whether they were found, never what they are."""
    from semval.config import IA_S3_ACCESS_ENV, IA_S3_SECRET_ENV
    from semval.sampling.archive import ArchiveAuth

    auth = ArchiveAuth.from_env()
    if auth is None:
        logging.getLogger(__name__).info(
            "Wayback CDX queries are anonymous (%s and %s not both set)",
            IA_S3_ACCESS_ENV, IA_S3_SECRET_ENV,
        )  # fmt: skip
    else:
        logging.getLogger(__name__).info("Wayback CDX queries are authenticated")
    return auth


def _depth(args: argparse.Namespace) -> int:
    from semval.sampling.depth import load_depth, render_depth_md, run_depth, write_depth

    if args.report_only is not None:
        report, json_path = load_depth(args.report_only), args.report_only
    else:
        from semval.sampling.adapters import adapters_for
        from semval.sampling.depth import depth_sources
        from semval.sampling.fetch import PoliteFetcher
        from semval.sampling.index import DiscoveryMethod, UrlIndex

        logging.basicConfig(
            level=logging.INFO, format="%(asctime)s %(threadName)s %(levelname)s %(message)s"
        )
        registry = load_sources(args.sources)
        sources = depth_sources(registry, args.countries)
        auth = _archive_auth()
        with UrlIndex(args.index) as index:
            report = run_depth(
                sources,
                adapters_for(registry),
                args.since,
                args.until,
                index=index,
                fetcher_factory=lambda gate: PoliteFetcher(
                    cache_dir=args.cache_dir, host_gate=gate, auth=auth
                ),
                methods=[DiscoveryMethod(m) for ms in args.methods for m in ms],
                sample_per_year=args.sample_per_year,
                max_sitemaps_per_year=args.max_sitemaps_per_year,
                refresh_sitemaps=args.refresh_sitemaps,
                date_children=args.date_children,
                max_child_dates=args.max_child_dates,
                cc_crawls_per_year=args.cc_crawls_per_year,
                listing_days_per_year=args.listing_days_per_year,
                paged_pages_per_year=args.paged_pages_per_year,
                countries=args.countries,
            )
        json_path = write_depth(report, args.out_dir)
        print(f"counts: {json_path}")
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(render_depth_md(report, json_path), encoding="utf-8")
    print(f"report: {args.report}")
    return 0


def _pool_plan(args: argparse.Namespace) -> int:
    from semval.sampling.depth import load_depth
    from semval.sampling.index import UrlIndex
    from semval.sampling.pool import newest_depth, plan_pool, render_plan, write_plan

    depth_path = args.depth or newest_depth(args.depth_dir)
    registry = load_sources(args.sources)
    with UrlIndex(args.index) as index:
        plan = plan_pool(
            load_depth(depth_path),
            registry,
            index,
            countries=args.countries,
            since=args.since,
            until=args.until,
            per_year=args.per_year,
            max_source_share=args.max_source_share,
            include_partial_paywall=args.include_partial_paywall,
            cap_exempt_thin=args.cap_exempt_thin,
            depth_path=Path(depth_path).as_posix(),
        )
    print(render_plan(plan))
    print(f"plan: {write_plan(plan, args.out)}")
    return 0


def _pool_collect(args: argparse.Namespace) -> int:
    from semval.sampling.adapters import adapters_for
    from semval.sampling.fetch import PoliteFetcher
    from semval.sampling.index import UrlIndex
    from semval.sampling.pool import collect_pool, load_plan

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(threadName)s %(levelname)s %(message)s"
    )
    plan = load_plan(args.plan)
    registry = load_sources(args.sources)
    auth = _archive_auth()
    with UrlIndex(args.index) as index:
        manifest = collect_pool(
            plan,
            registry,
            adapters_for(registry),
            index=index,
            fetcher_factory=lambda gate: PoliteFetcher(
                cache_dir=args.cache_dir, host_gate=gate, auth=auth
            ),
            raw_dir=args.raw_dir,
            out_dir=args.out_dir,
            name=args.name,
            max_requests=args.max_requests,
        )
    for key, counts in manifest.stats.items():
        print(f"{key}: " + ", ".join(f"{k}={v}" for k, v in counts.items()))
    print(f"documents: {len(manifest.documents)}, requests: {manifest.requests}")
    if manifest.stopped_early:
        print(f"stopped early: {manifest.stopped_early} (rerun to resume)")
    print(f"pool: {args.out_dir / (args.name + '.yaml')}")
    return 0


def _share(text: str) -> float:
    value = float(text)
    if not 0 < value <= 1:
        raise argparse.ArgumentTypeError(f"must be in (0, 1]: {text}")
    return value


def _resolve_setup(args: argparse.Namespace) -> tuple[Any, Any, list[Any]]:
    """The saved setup with the command-line overrides applied, its spec, and the local
    few-shot files skipped because they are missing."""
    from semval.tagging.setups import (
        apply_overrides,
        load_setup,
        parse_options,
        skip_missing_few_shot,
        to_spec,
    )

    if args.no_few_shot and args.few_shot_file:
        raise SystemExit("--no-few-shot contradicts --few-shot-file")
    try:
        setup = load_setup(args.tagger)
        files = [] if args.no_few_shot else args.few_shot_file
        skipped: list[Any] = []
        if files is None:  # the setup's own list: a missing local file is skipped
            setup, skipped = skip_missing_few_shot(setup, args.tagger)
        setup = apply_overrides(
            setup,
            model=args.model,
            effort=args.effort,
            level=args.level,
            unit=args.unit,
            framework=args.framework,
            prompt=args.prompt,
            few_shot_files=files,
            batch=args.batch,
            options=parse_options(args.option) or None,
        )
        return setup, to_spec(setup), skipped
    except ValueError as e:
        raise SystemExit(f"error: tagger {args.tagger}: {e}") from None


def _tag(args: argparse.Namespace) -> int:
    from semval.tagging.fewshot import load_fewshot_files
    from semval.tagging.runner import run_tagging

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    setup, spec, skipped = _resolve_setup(args)
    files = [f.as_posix() for f in setup.few_shot_files]
    if args.dry_run:
        print(f"setup: {args.tagger}")
        if setup.description:
            print(f"description: {setup.description}")
        print(f"spec: {spec.model_dump_json()}")
        print(f"few-shot files: {', '.join(files) or 'none (zero-shot)'}")
        for p in skipped:
            print(f"skipped (not found): {p.as_posix()}")
        if skipped and not files:
            print("no few-shot file found: this run would be zero-shot")
        return 0
    try:
        few_shot = load_fewshot_files(setup.few_shot_files)
    except (OSError, ValueError) as e:
        raise SystemExit(f"cannot load few-shot examples: {e}") from None
    try:
        m = run_tagging(
            spec,
            args.sample,
            run_id=args.run_id,
            limit=args.limit,
            limit_per_country=args.limit_per_country,
            few_shot=few_shot,
            few_shot_files=files,
            setup_name=args.tagger,
        )
    except (OSError, ValueError) as e:
        raise SystemExit(f"error: {e}") from None
    return _report_run(m)


def _report_run(m: Any) -> int:
    from semval.tagging.base import RunStatus

    u = m.usage_totals
    print(f"run {m.run_id}: {m.status}, {len(m.segments_done)} segments done")
    print(
        f"tokens: in={u.input_tokens} out={u.output_tokens} "
        f"cache_write={u.cache_creation_input_tokens} cache_read={u.cache_read_input_tokens}"
    )
    print(
        f"cost: ${m.cost_usd:.4f}; refused: {len(m.refused_segments)}; "
        f"failed: {len(m.failures)}; served by a fallback model: {len(m.served_by)}"
    )
    exit_codes = {RunStatus.DONE: 0, RunStatus.FAILED: 1, RunStatus.STOPPED_BUDGET: 3}
    return exit_codes.get(m.status, 1)


def _review(args: argparse.Namespace) -> int:
    from semval.review.session import open_session
    from semval.review.texts import ReviewSource

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.source == ReviewSource.TOUCHE23_FEWSHOT:
        return _serve(_fewshot_session(args), args)
    if not args.run:
        raise SystemExit("give at least one --run RUN_ID (repeat it to pool several runs)")
    try:
        session = open_session(args.run, blind=args.blind, labeller=args.labeller)
    except ValueError as e:
        raise SystemExit(str(e)) from None
    return _serve(session, args)


def _serve(session: Any, args: argparse.Namespace) -> int:
    from semval.review.server import serve

    try:
        serve(session, args.port, open_browser=args.open)
    except OSError as e:
        raise SystemExit(f"cannot serve on 127.0.0.1:{args.port}: {e}") from None
    return 0


def _fewshot_session(args: argparse.Namespace) -> Any:
    from semval.datasets.touche23 import DEFAULT_DIR, load_split
    from semval.review.fewshot_session import open_candidate_session
    from semval.tagging.fewshot_candidates import SELECTION_SPLITS, load_candidates

    candidates = load_candidates(DEFAULT_DIR)
    if not candidates:
        raise SystemExit("no candidates yet: run `semval fewshot candidates` first")
    items = [i for s in SELECTION_SPLITS for i in load_split(s, DEFAULT_DIR)]
    return open_candidate_session(candidates, items, labeller=args.labeller)


def _fewshot_candidates(args: argparse.Namespace) -> int:
    from semval.review.fewshot_session import FRAMEWORK_ID
    from semval.tagging.claude import make_client
    from semval.tagging.fewshot_candidates import (
        FewShotDrafter,
        draft_candidates,
        load_candidates,
        select_candidates,
    )
    from semval.tagging.ledger import BudgetExceeded, CostLedger
    from semval.values import FRAMEWORK_DIR, LEAF_LEVEL, load_framework

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    ledger = CostLedger()
    ledger.total()  # fail closed on a damaged ledger before spending anything
    before = ledger.total()
    fw = load_framework(FRAMEWORK_DIR / f"{FRAMEWORK_ID}.yaml")
    drafter = FewShotDrafter(make_client(), ledger, fw.target_set(LEAF_LEVEL))
    items = select_candidates(args.n, args.seed, args.dir)
    try:
        path = draft_candidates(drafter, items, args.dir)
    except BudgetExceeded as e:
        print(f"stopped at the budget cap: {e}")
        return 3
    n = len(load_candidates(args.dir))
    print(f"{path}: {n} candidates; cost ${ledger.total() - before:.4f}")
    return 0


def _fewshot_finalize(args: argparse.Namespace) -> int:
    from semval.datasets.touche23 import load_split
    from semval.review.labels import LabelStore, label_paths
    from semval.tagging.fewshot import finalize, stance_counts, write_fewshot
    from semval.tagging.fewshot_candidates import SELECTION_SPLITS, load_candidates

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    candidates = load_candidates(args.dir)
    items = {i.id: i for s in SELECTION_SPLITS for i in load_split(s, args.dir)}
    store = LabelStore(label_paths(args.labels_dir, args.labeller)[0])
    examples = finalize(candidates, items, store.all(), args.labeller)
    if not examples:
        raise SystemExit("no judged candidates: review them first (--source touche23-fewshot)")
    write_fewshot(args.out, examples)
    print(f"{args.out}: {len(examples)} examples of {len(candidates)} candidates")
    print(f"tags by stance: {stance_counts(examples)}")
    return 0


def _fewshot_from_labels(args: argparse.Namespace) -> int:
    from semval.tagging.label_examples import assess, pick, write_local_fewshot
    from semval.tagging.runfiles import RunPaths

    paths = RunPaths(samples_dir=args.samples_dir, raw_dir=args.raw_dir, runs_dir=args.runs_dir)
    try:
        a = assess(args.run, args.labeller, paths=paths, labels_dir=args.labels_dir)
    except (OSError, ValueError) as e:
        raise SystemExit(str(e)) from None
    examples = pick(a.candidates, args.n)
    print(
        f"{len(a.candidates)} qualifying paragraphs of {a.paragraphs_with_reject_or_mention} "
        f"with a reject or mention tag; disqualified by rule: {dict(a.disqualified)}"
    )
    if not examples:
        raise SystemExit("no paragraph qualifies; nothing written")
    docs = write_local_fewshot(args.out, examples, run_id=args.run, labeller=args.labeller)
    from collections import Counter

    langs = Counter(e.language for e in examples)
    stances = Counter(t.stance for e in examples for t in e.tags)
    print(f"{args.out}: {len(examples)} examples (local only, not for commit)")
    print(f"by language: {dict(langs)}; tags by stance: {dict(stances)}")
    print(f"source documents (exclude from scoring): {docs}")
    return 0


def _touche_download(args: argparse.Namespace) -> int:
    from semval.datasets.touche23 import download, load_split

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    download(args.dir)
    for split in ("train", "validation", "test"):
        print(f"{split}: {len(load_split(split, args.dir))} items")
    return 0


def _touche_build_proxy(args: argparse.Namespace) -> int:
    from semval.datasets.touche23 import ClaudeTranslator, build_greek_proxy, load_proxy
    from semval.tagging.claude import make_client
    from semval.tagging.ledger import BudgetExceeded, CostLedger

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    ledger = CostLedger()
    ledger.total()  # fail closed on a damaged ledger before spending anything
    before = ledger.total()
    translator = ClaudeTranslator(make_client(), ledger)
    try:
        path = build_greek_proxy(
            translator, n=args.n, seed=args.seed, split=args.split, data_dir=args.dir
        )
    except BudgetExceeded as e:
        print(f"stopped at the budget cap: {e}")
        return 3
    print(f"{path}: {len(load_proxy(args.dir))} items; cost ${ledger.total() - before:.4f}")
    return 0


def _touche_make_sample(args: argparse.Namespace) -> int:
    from semval.datasets.touche23_samples import make_touche_sample
    from semval.tagging.runfiles import load_sample

    path = make_touche_sample(
        args.name, split=args.split, n=args.n, seed=args.seed, proxy=args.proxy, data_dir=args.dir
    )
    sample = load_sample(args.name, path.parent)
    print(f"{path}: {len(sample.documents)} documents")
    return 0


def _touche_gold_for_evaluate(fw: Any, data_dir: Path) -> Any:
    from semval.datasets.touche23_samples import touche_gold

    return lambda sample, level: touche_gold(sample, fw, level, data_dir)


def _evaluate(args: argparse.Namespace) -> int:
    from semval.evaluation.report import EvalSetup, build_results, write_report
    from semval.review.labels import LabelStore, label_paths
    from semval.tagging.runfiles import RunPaths, load_run
    from semval.values import load_framework

    paths = RunPaths(
        samples_dir=args.samples_dir,
        raw_dir=args.raw_dir,
        framework_dir=args.framework_dir,
        runs_dir=args.runs_dir,
    )
    try:
        framework_id = load_run(args.runs_dir, args.run[0]).spec.framework_id
        fw = load_framework(args.framework_dir / f"{framework_id}.yaml")
        setup = EvalSetup(
            framework=fw,
            paths=paths,
            labels=LabelStore(label_paths(args.labels_dir, args.labeller)[0]).all(),
            gold=_touche_gold_for_evaluate(fw, args.touche_dir),
            en_sample=args.en_sample,
            el_sample=args.el_sample,
            owner_sample=args.owner_sample,
            scoring_level=args.scoring_level,
        )
        results = build_results(args.run, setup)
    except (OSError, ValueError) as e:
        raise SystemExit(str(e)) from None
    out = write_report(results, args.out, args.scoring_level)
    print(f"{out}: {len(results)} configurations from {len(args.run)} runs")
    return 0


def _sample_derive(args: argparse.Namespace) -> int:
    from semval.sampling.sample import derive_sample, write_manifest
    from semval.tagging.runfiles import load_sample

    ids = list(args.id)
    if args.ids_file:
        ids += [
            x.strip() for x in args.ids_file.read_text(encoding="utf-8").splitlines() if x.strip()
        ]
    try:
        manifest = derive_sample(load_sample(args.base, DEFAULT_SAMPLES_DIR), args.name, ids)
    except ValueError as e:
        raise SystemExit(str(e)) from e
    print(f"{write_manifest(manifest, DEFAULT_SAMPLES_DIR)}: {len(manifest.documents)} documents")
    return 0


def _sample_weighted(args: argparse.Namespace) -> int:
    import yaml

    from semval.sampling.sample import write_manifest
    from semval.sampling.weighted_sample import allocate, check_texts, draw
    from semval.sampling.weights import (
        PoolView,
        build_scheme,
        load_weights_setup,
    )
    from semval.sources import SourceCategory, load_sources
    from semval.tagging.runfiles import load_sample

    try:
        manifest = load_sample(args.pool, args.pool_dir)
        setup = load_weights_setup(args.weights, args.weights_dir)
        registry = {s.id: s for s in load_sources(args.sources)}
        view = PoolView.from_manifest(manifest)
        weights = build_scheme(setup).assign_weights(view, registry)
        alloc = allocate(weights, view, args.per_year)
    except (ValueError, OSError) as e:
        print(f"error: {e}")
        return 1
    sample = draw(alloc, view, args.seed, args.name, manifest)

    codes = {c.value: "".join(w[0] for w in c.value.split("_")) for c in SourceCategory}
    for key in sorted(alloc.counts, key=lambda k: (k.split(":")[0], int(k.split(":")[1]))):
        counts = alloc.counts[key]
        by_group: dict[str, int] = {}
        for sid, k in counts.items():
            g = weights.group_of.get(sid, sid)
            by_group[g] = by_group.get(g, 0) + k
        groups = "  ".join(
            f"{codes.get(g, g)} {by_group.get(g, 0)}" for g in alloc.target_mix.get(key, by_group)
        )
        flag = "  [mix-limited]" if key in alloc.mix_limited else ""
        notes = "; ".join(alloc.notes.get(key, []))
        print(
            f"{key.replace(':', ' ')}  {sum(counts.values()):3d}  {groups}{flag}  {notes}".rstrip()
        )
    print(
        f"documents {len(sample.documents)}, country-years {len(alloc.counts)}, "
        f"mix-limited {len(alloc.mix_limited)}, short {len(alloc.short)}"
    )

    missing = check_texts(sample, args.raw_dir)
    if missing:
        print(f"missing texts for {len(missing)} documents:")
        for doc_id in missing:
            print(f"  {doc_id}")
        return 1
    if args.dry_run:
        return 0
    out = write_manifest(sample, args.samples_dir)
    record = {
        "seed": args.seed,
        "n": args.per_year,
        "weights": weights.model_dump(mode="json"),
        "allocation": alloc.model_dump(mode="json"),
    }
    # Kept out of the samples folder's top level, where every *.yaml is read as a sample.
    weights_path = args.samples_dir / "weights" / f"{args.name}.yaml"
    weights_path.parent.mkdir(parents=True, exist_ok=True)
    weights_path.write_text(
        yaml.safe_dump(record, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )
    print(f"{out}, {weights_path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="semval")
    sub = parser.add_subparsers(dest="command", required=True)
    cov = sub.add_parser("coverage", help="write the source coverage report")
    cov.add_argument("--sources", type=Path, default=DEFAULT_SOURCES)
    cov.add_argument("--out", type=Path, default=DEFAULT_OUT)
    cov.add_argument(
        "--year",
        type=int,
        default=date.today().year,
        help="year that open-ended sources and the last period run to (default: this year)",
    )
    cov.set_defaults(func=_coverage)

    smp = sub.add_parser("sample", help="collect an opinion sample through the source adapters")
    smp.add_argument("--countries", nargs="+", default=[], help="ISO codes, e.g. GR GB")
    smp.add_argument("--source", nargs="+", default=[], help="source ids (default: by country)")
    smp.add_argument("--per-country", type=int, default=40)
    smp.add_argument("--since", type=date.fromisoformat, required=True)
    smp.add_argument("--until", type=date.fromisoformat, default=date.today())
    smp.add_argument("--name", required=True, help="writes data/samples/<name>.yaml")
    smp.add_argument("--sources", type=Path, default=DEFAULT_SOURCES, help="registry file")
    smp.add_argument("--max-requests", type=int, default=600, help="stop after this many")
    smp.set_defaults(func=_sample)

    from semval.sampling.fetch import DEFAULT_CACHE_DIR
    from semval.sampling.index import DEFAULT_INDEX_PATH, RESETTABLE, FetchStatus

    idx = sub.add_parser("index", help="the URL index (fetch once)")
    idx_sub = idx.add_subparsers(dest="index_command", required=True)
    bf = idx_sub.add_parser(
        "backfill", help="mark every URL already fetched (HTTP cache, raw docs, samples) as OK"
    )
    bf.add_argument("--index", type=Path, default=DEFAULT_INDEX_PATH)
    bf.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    bf.add_argument("--raw-dir", type=Path, default=Path("data/raw"))
    bf.add_argument("--samples-dir", type=Path, default=DEFAULT_SAMPLES_DIR)
    bf.set_defaults(func=_index_backfill)
    rs = idx_sub.add_parser(
        "reset",
        help="set a source's rows of the given statuses back to pending (re-parse after a fix)",
        description="Sets the rows of one source whose status is one of --status (and whose "
        "page date, else discovery date, is in --since/--until) back to pending, so that the "
        "next pool collect parses them again. Only rows whose page is in the HTTP cache (not "
        "an archived capture, not an alias) are reset: their re-parse makes no request. "
        "With --include-ok, OK rows too: the pool parses held documents again and replaces "
        "their text.",
    )
    rs.add_argument("--index", type=Path, default=DEFAULT_INDEX_PATH)
    rs.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    rs.add_argument("--source", required=True, help="source id, e.g. gr-tanea-website")
    rs.add_argument(
        "--status",
        action="append",
        required=True,
        choices=[str(s) for s in (*RESETTABLE, FetchStatus.OK)],
        help="a status to reset (repeatable); ok needs --include-ok",
    )
    rs.add_argument(
        "--include-ok",
        action="store_true",
        help="allow --status ok: held documents are parsed again from the cache and replaced",
    )
    rs.add_argument("--since", type=date.fromisoformat, default=None)
    rs.add_argument("--until", type=date.fromisoformat, default=None)
    rs.set_defaults(func=_index_reset, parser=rs)

    from semval.sampling.depth import DEFAULT_DEPTH_DIR, DEFAULT_MAX_CHILD_DATES, DEFAULT_REPORT
    from semval.sampling.discovery.listing import DEFAULT_DAYS_PER_YEAR as DEFAULT_LISTING_DAYS
    from semval.sampling.discovery.paged import DEFAULT_PAGES_PER_YEAR as DEFAULT_PAGED_PAGES

    dp = sub.add_parser(
        "depth",
        help="archive depth: opinion-type URLs per source and year (counts only)",
        description="Discovers article URLs (sitemaps, day and paged listings, archive indexes), adds them "
        "to the URL index and counts them per source and year; opaque sources get a small fetched sample "
        "per year. Writes "
        "data/depth/<date>-<methods>.json and the Markdown report. Resumable: a rerun reuses "
        "the HTTP cache and the URL index.",
    )
    dp.add_argument("--countries", nargs="+", default=["GR", "GB"], help="ISO codes")
    dp.add_argument("--since", type=date.fromisoformat, default=date(2005, 1, 1))
    dp.add_argument("--until", type=date.fromisoformat, default=date.today())
    dp.add_argument(
        "--methods",
        nargs="+",
        type=_depth_methods,
        default=[["sitemap"]],
        metavar="METHOD",
        help="discovery methods, any of sitemap, listing (day listings of hand-written "
        "adapters), paged (paginated section listings of hand-written adapters), wayback, "
        "commoncrawl (spaces or commas)",
    )
    dp.add_argument(
        "--listing-days-per-year",
        type=_positive_int,
        default=DEFAULT_LISTING_DAYS,
        help="day listing pages read per source and year, evenly spread; counts scaled (~)",
    )
    dp.add_argument(
        "--paged-pages-per-year",
        type=_positive_int,
        default=DEFAULT_PAGED_PAGES,
        help="paginated listing pages read per source and year, evenly spread over the "
        "year's pages; counts scaled (~)",
    )
    dp.add_argument(
        "--cc-crawls-per-year",
        type=_positive_int,
        default=2,
        help="Common Crawl crawls asked per year, evenly spread (each is a request per prefix)",
    )
    dp.add_argument(
        "--sample-per-year", type=int, default=5, help="pages judged per source-year if needed"
    )
    dp.add_argument(
        "--max-sitemaps-per-year",
        type=int,
        default=24,
        help="dated sitemaps read per series and year; more are sampled and counts scaled (~)",
    )
    dp.add_argument(
        "--refresh-sitemaps",
        action="store_true",
        help="re-fetch sitemaps and archive-index answers (never articles)",
    )
    dp.add_argument(
        "--date-children",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="date each undated child sitemap by fetching one of its articles (~)",
    )
    dp.add_argument(
        "--max-child-dates",
        type=int,
        default=DEFAULT_MAX_CHILD_DATES,
        help="child-dating tries (one article each, failed ones too) per source",
    )
    dp.add_argument("--sources", type=Path, default=DEFAULT_SOURCES, help="registry file")
    dp.add_argument("--index", type=Path, default=DEFAULT_INDEX_PATH)
    dp.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    dp.add_argument("--out-dir", type=Path, default=DEFAULT_DEPTH_DIR)
    dp.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    dp.add_argument(
        "--report-only", type=Path, metavar="JSON", help="only regenerate the report from JSON"
    )
    dp.set_defaults(func=_depth)

    from semval.sampling.pool import DEFAULT_PLAN, DEFAULT_POOL_DIR, POOL_NAME

    pl = sub.add_parser("pool", help="the article pool: plan (counts only), then collect")
    pl_sub = pl.add_subparsers(dest="pool_command", required=True)
    pp = pl_sub.add_parser(
        "plan",
        help="per country-year targets, sources, pages and hours; no article fetches",
        description="Reads the depth JSON and the URL index; writes data/pool/plan.json "
        "(counts only) and prints the targets, the pages expected and the estimated hours.",
    )
    pp.add_argument("--countries", nargs="+", default=["GR", "GB"], help="ISO codes")
    pp.add_argument("--since", type=int, default=2005, help="first year")
    pp.add_argument("--until", type=int, default=date.today().year, help="last year")
    pp.add_argument("--per-year", type=_positive_int, default=300, help="target per country-year")
    pp.add_argument("--max-source-share", type=_share, default=0.4)
    pp.add_argument("--depth", type=Path, help="depth JSON (default: the newest in --depth-dir)")
    pp.add_argument("--depth-dir", type=Path, default=DEFAULT_DEPTH_DIR)
    pp.add_argument("--include-partial-paywall", action="store_true")
    pp.add_argument(
        "--cap-exempt-thin",
        action="store_true",
        help="no source-share cap for country-years expected under 50 (recorded in the plan)",
    )
    pp.add_argument("--sources", type=Path, default=DEFAULT_SOURCES, help="registry file")
    pp.add_argument("--index", type=Path, default=DEFAULT_INDEX_PATH)
    pp.add_argument("--out", type=Path, default=DEFAULT_PLAN)
    pp.set_defaults(func=_pool_plan)
    pc = pl_sub.add_parser(
        "collect",
        help="fetch the planned pool (owner-approved runs only); resumable",
        description="Fetches opinion pages per the plan, hosts in parallel, one request at a "
        "time per host; writes data/pool/<name>.yaml (references only). A rerun resumes.",
    )
    pc.add_argument("--plan", type=Path, default=DEFAULT_PLAN)
    pc.add_argument("--max-requests", type=_positive_int, default=20000, help="overall budget")
    pc.add_argument("--name", default=POOL_NAME)
    pc.add_argument("--sources", type=Path, default=DEFAULT_SOURCES, help="registry file")
    pc.add_argument("--index", type=Path, default=DEFAULT_INDEX_PATH)
    pc.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    pc.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
    pc.add_argument("--out-dir", type=Path, default=DEFAULT_POOL_DIR)
    pc.set_defaults(func=_pool_collect)

    from semval.config import Effort
    from semval.models import registry
    from semval.units import UnitLevel

    tag = sub.add_parser(
        "tag",
        help="tag a sample with a saved setup (resumable; see data/runs/)",
        description="Start from a saved setup (data/taggers/NAME.yaml) and override single "
        "fields with the flags. Exit status: 0 done, 1 failed segments or error, "
        "3 stopped at the budget cap.",
    )
    tag.add_argument("--sample", required=True, help="name of data/samples/<name>.yaml")
    tag.add_argument(
        "--tagger", default="sonnet-high", help="saved setup name (default: %(default)s)"
    )
    tag.add_argument("--model", type=str, choices=registry().requestable())
    tag.add_argument("--effort", type=Effort, choices=list(Effort))
    tag.add_argument("--level", help="framework level id, e.g. leaf")
    tag.add_argument("--unit", type=UnitLevel, choices=list(UnitLevel))
    tag.add_argument("--framework", help="framework id")
    tag.add_argument("--prompt", help="prompt id, a file in data/prompts")
    tag.add_argument(
        "--few-shot-file",
        type=Path,
        action="append",
        help="YAML few-shot examples; repeat to concatenate in order (replaces the setup's list)",
    )
    tag.add_argument(
        "--no-few-shot", action="store_true", help="zero-shot, whatever the setup says"
    )
    tag.add_argument(
        "--batch",
        action=argparse.BooleanOptionalAction,
        help="use Message Batches (50%% cost)",
    )
    tag.add_argument(
        "--option",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="kind-specific setting, e.g. lexicon_file=PATH; repeatable; true/false, "
        "integers and decimals are read as such",
    )
    tag.add_argument("--limit-per-country", type=int, help="documents per country")
    tag.add_argument("--limit", type=int, help="documents in all")
    tag.add_argument("--run-id", help="resume this run, or name a new one")
    tag.add_argument(
        "--dry-run", action="store_true", help="print the resolved setup and spec; run nothing"
    )
    tag.set_defaults(func=_tag)

    from semval.review.texts import ReviewSource

    rev = sub.add_parser(
        "review",
        help="open the local review page (http://127.0.0.1 only) to judge tags",
        description="Verdicts autosave to data/labels/<labeller>/labels.jsonl.",
    )
    rev.add_argument("--run", action="append", default=[], help="run id; repeat to pool runs")
    rev.add_argument(
        "--blind", action="store_true", help="only unjudged tags, without saying which run"
    )
    rev.add_argument(
        "--labeller", default=DEFAULT_LABELLER, help=f"who is judging (default: {DEFAULT_LABELLER})"
    )
    rev.add_argument("--port", type=int, default=8765, help="0 picks a free port")
    rev.add_argument(
        "--source", type=ReviewSource, choices=list(ReviewSource), default=ReviewSource.RUNS
    )
    rev.add_argument("--open", action="store_true", help="open the page in the browser")
    rev.set_defaults(func=_review)
    from semval.datasets.touche23 import DEFAULT_DIR as TOUCHE_DIR

    fsh = sub.add_parser("fewshot", help="Touché23 few-shot examples: draft, then finalize")
    fsh_sub = fsh.add_subparsers(dest="fewshot_command", required=True)
    cd = fsh_sub.add_parser(
        "candidates",
        help="select items and draft stances with Claude (costs money; resumable)",
        description="Exit status: 0 done, 3 stopped at the budget cap.",
    )
    cd.add_argument("--n", type=int, default=20)
    cd.add_argument("--seed", type=int, default=1)
    cd.add_argument("--dir", type=Path, default=TOUCHE_DIR)
    cd.set_defaults(func=_fewshot_candidates)
    fz = fsh_sub.add_parser("finalize", help="write the owner-confirmed examples to YAML")
    fz.add_argument("--labeller", default=DEFAULT_LABELLER)
    fz.add_argument("--dir", type=Path, default=TOUCHE_DIR)
    fz.add_argument("--labels-dir", type=Path, default=DEFAULT_LABELS_DIR)
    fz.add_argument("--out", type=Path, default=DEFAULT_FEWSHOT_PATH)
    fz.set_defaults(func=_fewshot_finalize)

    fl = fsh_sub.add_parser(
        "from-labels",
        help="local in-domain examples from paragraphs the owner confirmed (never committed)",
    )
    fl.add_argument("--run", required=True, help="paragraph-unit run id")
    fl.add_argument("--labeller", default=DEFAULT_LABELLER)
    fl.add_argument("--n", type=int, default=6)
    fl.add_argument("--out", type=Path, default=DEFAULT_LOCAL_FEWSHOT_PATH)
    fl.add_argument("--labels-dir", type=Path, default=DEFAULT_LABELS_DIR)
    fl.add_argument("--runs-dir", type=Path, default=DEFAULT_RUNS_DIR)
    fl.add_argument("--samples-dir", type=Path, default=DEFAULT_SAMPLES_DIR)
    fl.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
    fl.set_defaults(func=_fewshot_from_labels)

    tou = sub.add_parser("touche23", help="Touché23-ValueEval data and the Greek proxy")
    tou_sub = tou.add_subparsers(dest="touche_command", required=True)
    dl = tou_sub.add_parser("download", help="fetch the raw TSVs (CC BY 4.0) from Zenodo")
    dl.add_argument("--dir", type=Path, default=TOUCHE_DIR)
    dl.set_defaults(func=_touche_download)
    bp = tou_sub.add_parser(
        "build-proxy",
        help="machine-translate a seeded sample into Greek with Claude (costs money)",
        description="Exit status: 0 done, 3 stopped at the budget cap.",
    )
    bp.add_argument("--n", type=int, default=100)
    bp.add_argument("--seed", type=int, default=1)
    bp.add_argument("--split", choices=["train", "validation", "test"], default="test")
    bp.add_argument("--dir", type=Path, default=TOUCHE_DIR)
    bp.set_defaults(func=_touche_build_proxy)
    ms = tou_sub.add_parser(
        "make-sample", help="the split (or the Greek proxy) as a sample for `semval tag`"
    )
    ms.add_argument("--name", required=True)
    ms.add_argument("--split", choices=["train", "validation", "test"], default="test")
    ms.add_argument("--n", type=int, default=300)
    ms.add_argument("--seed", type=int, default=1)
    ms.add_argument("--proxy", action="store_true", help="exactly the Greek proxy items")
    ms.add_argument("--dir", type=Path, default=TOUCHE_DIR)
    ms.set_defaults(func=_touche_make_sample)

    sd = sub.add_parser("sample-derive", help="a new sample of chosen documents of another")
    sd.add_argument("--from", dest="base", required=True, help="name of the base sample")
    sd.add_argument("--name", required=True)
    sd.add_argument("--id", action="append", default=[], help="document id (repeatable)")
    sd.add_argument("--ids-file", type=Path, help="file with one document id per line")
    sd.set_defaults(func=_sample_derive)

    sw = sub.add_parser(
        "sample-weighted",
        help="draw a tagging sample from the pool with a weighting scheme (no network)",
    )
    sw.add_argument("--pool", default="pool-v0", help="pool name in --pool-dir")
    sw.add_argument("--weights", default="category-mix-v1", help="setup in --weights-dir")
    sw.add_argument("--per-year", type=int, default=50, help="articles per country-year")
    sw.add_argument("--seed", type=int, default=20261207)
    sw.add_argument("--name", required=True, help="writes <samples-dir>/<name>.yaml")
    sw.add_argument("--dry-run", action="store_true", help="print the table only")
    sw.add_argument("--pool-dir", type=Path, default=Path("data/pool"))
    sw.add_argument("--samples-dir", type=Path, default=DEFAULT_SAMPLES_DIR)
    sw.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
    sw.add_argument("--weights-dir", type=Path, default=Path("data/weights"))
    sw.add_argument("--sources", type=Path, default=DEFAULT_SOURCES)
    sw.set_defaults(func=_sample_weighted)

    from semval.evaluation.report import (
        DEFAULT_EL_SAMPLE,
        DEFAULT_EN_SAMPLE,
        DEFAULT_OWNER_SAMPLE,
        SCORING_LEVEL,
    )
    from semval.evaluation.report import (
        DEFAULT_OUT as DEFAULT_EVAL_OUT,
    )
    from semval.values import FRAMEWORK_DIR as FW_DIR

    ev = sub.add_parser(
        "evaluate",
        help="score tagging runs and write the evaluation report",
        description="Groups runs into configurations by spec; each input is told by the "
        "run's input_sample.",
    )
    ev.add_argument("--run", action="append", required=True, help="run id; repeat for all runs")
    ev.add_argument("--labeller", default=DEFAULT_LABELLER, help="whose labels are the stance gold")
    ev.add_argument("--out", type=Path, default=DEFAULT_EVAL_OUT)
    ev.add_argument("--scoring-level", default=SCORING_LEVEL)
    ev.add_argument("--en-sample", default=DEFAULT_EN_SAMPLE)
    ev.add_argument("--el-sample", default=DEFAULT_EL_SAMPLE)
    ev.add_argument("--owner-sample", default=DEFAULT_OWNER_SAMPLE)
    ev.add_argument("--labels-dir", type=Path, default=DEFAULT_LABELS_DIR)
    ev.add_argument("--runs-dir", type=Path, default=DEFAULT_RUNS_DIR)
    ev.add_argument("--samples-dir", type=Path, default=DEFAULT_SAMPLES_DIR)
    ev.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
    ev.add_argument("--framework-dir", type=Path, default=FW_DIR)
    ev.add_argument("--touche-dir", type=Path, default=TOUCHE_DIR)
    ev.set_defaults(func=_evaluate)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)
