"""The article pool: a plan (counts only, no fetches), then the owner-gated collection.

**Plan.** Per country-year, the target is ``min(per_year, expected fetchable)``, where a
source-year's expected fetchable count is its opinion URLs (from the depth JSON) less its
expected losses. The target is shared among the sources in proportion to their expected counts;
none may take more than ``max_source_share`` of what is planned, and what a capped source
cannot take goes to the others; if they cannot absorb it, the target shrinks, and the cap is
re-applied to the shrunk total until it holds (fewer than ``1 / share`` sources plan nothing).
A source may set its own ``crawl.max_pool_share``; its cap is the lower of the two.
With ``cap_exempt_thin``, a country-year expected under ``THIN_THRESHOLD`` has no global cap
(a source's own cap still holds). A
country-year planned under ``THIN_THRESHOLD`` is still planned, with what exists, and marked
thin; the plan records what the cap forgoes per country-year. Each source-year target
is spread evenly over the 12 months by the candidate URLs the index dates in each month (page
date, else discovery date; undated URLs are never candidates); a month with too few candidates
passes its remainder to the months that have more. Partial-paywall sources join only when asked.

**Collection.** One worker per host group (as in depth), with a shared ``HostGate``: hosts run
in parallel, requests to one host one at a time. Candidates of a source-month are taken in the
depth hash-rank order; URLs already in the pool (OK, opinion, with a document) count without a
request; URLs the index says not to fetch are skipped. Pages are fetched through the URL index
(the archived copy if the live page is gone), and only opinion-type genres are kept; every
outcome is recorded in the index. A candidate's year may be an estimate (a
``sampled_child`` or ``first_capture`` date): the page's own date decides, so a page of
another year of the window is kept for that year and this year draws another (capped; see
``semval.sampling.pool_collect``). A stop (Ctrl-C, the request budget, a crash) leaves the index
consistent, and a rerun resumes without requesting anything twice.
"""

from semval.sampling.pool_collect import collect_pool
from semval.sampling.pool_plan import (
    DEFAULT_PLAN,
    DEFAULT_POOL_DIR,
    POOL_NAME,
    CountryYearPlan,
    GroupPlan,
    PoolPlan,
    SourceYearPlan,
    load_plan,
    newest_depth,
    plan_pool,
    render_plan,
    write_plan,
)

__all__ = [
    "DEFAULT_PLAN",
    "DEFAULT_POOL_DIR",
    "POOL_NAME",
    "CountryYearPlan",
    "GroupPlan",
    "PoolPlan",
    "SourceYearPlan",
    "collect_pool",
    "load_plan",
    "newest_depth",
    "plan_pool",
    "render_plan",
    "write_plan",
]
