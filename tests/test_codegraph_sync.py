"""Rule 3: the CodeGraph freshness report is read-only, and the repo never syncs the index.

The user-level CodeGraph hook syncs the index; this repository only reports staleness
(`codegraph_freshness.py`, UserPromptSubmit). In a linked worktree the report must not tell an
agent to run `codegraph sync` or `init`. Expectations are literal (CLAUDE.md Rule 11).
"""

import json
import os
import sys
from pathlib import Path

# A git hook or `git rebase --exec` exports these, and they override cwd for every git call below.
for _var in [k for k in os.environ if k.startswith("GIT_")]:
    del os.environ[_var]

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import codegraph_freshness as cg

PASS, FAIL = [], []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(
        ("  PASS  " if cond else "  FAIL  ")
        + name
        + (("\n          " + detail) if detail and not cond else "")
    )


print("\nworktree report: no remedy that a worktree must not run (rule 3)")
import contextlib
import io

_CG02 = {
    "initialized": True,
    "lastIndexed": "2026-10-21T00:00:00Z",
    "projectPath": str(ROOT),
    "pendingChanges": {"added": 0, "modified": 1, "removed": 0},
}
_CG03 = dict(_CG02, pendingChanges={}, projectPath="/elsewhere/main")
_RO = "the index describes main and is read-only in a worktree - read the files your branch changed directly"
check(
    "CG-02 in a worktree says read-only, literally",
    cg.evaluate(_CG02, ROOT, main_checkout=False)
    == [
        f"CG-02 codegraph reports 1 uningested change(s) (0 added, 1 modified, 0 removed) - {_RO}"
    ],
    str(cg.evaluate(_CG02, ROOT, main_checkout=False)),
)
check(
    "CG-03 in a worktree says read-only, literally",
    cg.evaluate(_CG03, ROOT, main_checkout=False)
    == [f"CG-03 the index describes '/elsewhere/main', not {str(ROOT)!r} - {_RO}"],
    str(cg.evaluate(_CG03, ROOT, main_checkout=False)),
)
check(
    "in the main checkout the remedies follow the CodeGraph rules",
    cg.evaluate(_CG02, ROOT)[0].endswith(f"runs `codegraph index {ROOT}` (agents report it)")
    and cg.evaluate(_CG03, ROOT)[0].endswith(
        "- indexing is the owner's decision: report it, do not run `codegraph init`"
    ),
)


def _report_as(main_checkout):
    saved = (cg.is_main_checkout, cg.status_or_reason, sys.argv)
    cg.is_main_checkout = lambda repo=ROOT: main_checkout
    cg.status_or_reason = lambda root=None, timeout=8: (
        dict(_CG02, pendingChanges={"modified": 2}),
        None,
    )
    sys.argv = ["codegraph_freshness.py", "--report"]
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            cg.main()
    finally:
        cg.is_main_checkout, cg.status_or_reason, sys.argv = saved
    return out.getvalue()


_wt = _report_as(False)
check(
    "the --report output in a worktree never tells an agent to run codegraph sync or init",
    "codegraph sync" not in _wt and "codegraph index" not in _wt
    and "codegraph init" not in _wt
    and "read-only in a worktree" in _wt,
    _wt,
)
check(
    "the --report output in the main checkout still says to sync",
    "`codegraph index " in _report_as(True),
)

print("\nsettings.json wiring (literal expectations)")
_settings = json.loads((ROOT / ".claude" / "settings.json").read_text())
_hooks = _settings["hooks"]


def commands(event):
    return [
        (h["command"], h["timeout"])
        for entry in _hooks.get(event, [])
        for h in entry["hooks"]
    ]


_ups = [
    (c, t) for c, t in commands("UserPromptSubmit") if "codegraph_freshness.py" in c
]
check("one UserPromptSubmit freshness hook", len(_ups) == 1, str(_ups))
check(
    "UserPromptSubmit freshness hook timeout is 30",
    _ups and _ups[0][1] == 30,
    str(_ups),
)
check(
    "UserPromptSubmit freshness hook stays report-only: it never syncs",
    _ups and "--sync-if-stale" not in _ups[0][0] and "codegraph sync" not in _ups[0][0],
    str(_ups),
)
check(
    "no SessionStart hook runs the freshness script: the user-level hook syncs",
    not [c for c, _ in commands("SessionStart") if "codegraph_freshness.py" in c],
)
check(
    "no registered hook syncs the index",
    "--sync-if-stale" not in (ROOT / ".claude" / "settings.json").read_text(),
)
check(
    "the catch-up step is not wired anywhere",
    "catch_up" not in (ROOT / ".claude" / "settings.json").read_text(),
)

print("\nroot AGENTS.md rule 3 states the worktree boundary")
_rule6 = next(
    l for l in (ROOT / "AGENTS.md").read_text().splitlines() if l.startswith("3. ")
)
for _needle in (
    "user-level",
    "CG-01..04",
    "linked worktree",
    "never run `codegraph sync` there",
    "read-only",
    "the files your branch changed directly",
):
    check(f"rule 3 mentions {_needle}", _needle in _rule6, _rule6)
check("rule 3 no longer names the post-merge hook", "post-merge" not in _rule6)
check("rule 3 does not mention the catch-up step", "catch_up" not in _rule6)
check(
    "rule 3 no longer tells every agent to sync before, during and after changes",
    "before, during, and after changes" not in _rule6,
)

print(f"\n  {len(PASS)} passed, {len(FAIL)} failed")
sys.exit(1 if FAIL else 0)
