"""Strategy bandit — pick the winning optimization strategy. Owner: agent C.

Multi-armed bandit over GEO strategies (Agent2UCB method): track per-strategy
reward, explore/exploit via UCB1, and adapt as the field moves
(competitor-aware). Rewards are 0-1 (e.g. a butter.experiments verdict mapped
to a score). stdlib-only (random + math + json).

UCB1 selection:
    choose argmax_i  mean_i + sqrt(2 * ln(total_pulls) / pulls_i)
with every arm pulled exactly once before any repeats (cold arms first), so
the exploration term is well-defined and no strategy is written off unseen.

CLI: butter bandit run --rounds n   (simulate seeded rewards, persists state)
      butter bandit report          (report current state)
State persists to $BUTTER_BANDIT (default bandit.json) so `run` then `report`
works across invocations.
"""
from __future__ import annotations

import json
import math
import os
import random
from pathlib import Path

# Default optimization strategies and a fixed simulated reward rate per
# strategy (a deterministic fixture: build-entity-graph is the clear winner).
DEFAULT_STRATEGIES = [
    {
        "id": "add-comparison-page",
        "name": "Add comparison page",
        "description": "Publish head-to-head 'X vs Y' pages targeting comparative queries.",
    },
    {
        "id": "add-schema",
        "name": "Add structured data",
        "description": "Add Schema.org Organization/WebSite/Product JSON-LD with sameAs links.",
    },
    {
        "id": "answer-first-rewrite",
        "name": "Answer-first rewrite",
        "description": "Lead pages with a direct answer to the question in the first paragraph.",
    },
    {
        "id": "add-statistics",
        "name": "Add statistics",
        "description": "Add citable numeric claims and stat blocks with primary sources.",
    },
    {
        "id": "build-entity-graph",
        "name": "Build entity graph",
        "description": "Build an entity graph linking the brand across the knowledge base.",
    },
    {
        "id": "add-faq",
        "name": "Add FAQ",
        "description": "Add FAQPage schema and Q&A sections to answer follow-up questions.",
    },
]

DEFAULT_RATES = {
    "add-comparison-page": 0.35,
    "add-schema": 0.50,
    "answer-first-rewrite": 0.45,
    "add-statistics": 0.62,
    "build-entity-graph": 0.82,
    "add-faq": 0.40,
}


class Bandit:
    """A UCB1 multi-armed bandit over optimization strategies."""

    def __init__(self, strategies: list[dict]) -> None:
        self.strategies = [dict(s) for s in (strategies or [])]
        self.counts = {s["id"]: 0 for s in self.strategies}
        self.rewards = {s["id"]: 0.0 for s in self.strategies}
        self.total_pulls = 0

    # -- selection --------------------------------------------------------- #

    def select(self) -> str:
        """Return the strategy id to try next (UCB1, cold arms first)."""
        ids = [s["id"] for s in self.strategies]
        if not ids:
            raise ValueError("no strategies configured")

        # Pull every arm once before repeating any arm: a cold arm has an
        # infinite exploration bonus, so it always wins UCB1 anyway; this makes
        # that explicit and keeps log(total) / counts well-defined.
        for sid in ids:
            if self.counts[sid] == 0:
                return sid

        total = self.total_pulls
        best, best_value = ids[0], -1.0
        for sid in ids:
            mean = self.rewards[sid] / self.counts[sid]
            ucb = mean + math.sqrt(2.0 * math.log(total) / self.counts[sid])
            if ucb > best_value:
                best, best_value = sid, ucb
        return best

    def update(self, strategy_id: str, reward: float) -> None:
        """Record a 0-1 reward for ``strategy_id`` (clamped to [0, 1])."""
        if strategy_id not in self.counts:
            raise ValueError(f"unknown strategy: {strategy_id}")
        r = max(0.0, min(1.0, float(reward)))
        self.counts[strategy_id] += 1
        self.rewards[strategy_id] += r
        self.total_pulls += 1

    # -- reporting --------------------------------------------------------- #

    def report(self) -> list[dict]:
        """Per-strategy stats, sorted best-first.

        Each row is {id, name, pulls, mean_reward, ucb, is_best}. ``ucb`` is
        None for never-pulled arms (infinite bonus). ``is_best`` marks the arm
        with the highest observed mean reward among pulled arms.
        """
        best_id: str | None = None
        best_mean = -1.0
        for s in self.strategies:
            sid = s["id"]
            if self.counts[sid] > 0:
                m = self.rewards[sid] / self.counts[sid]
                if m > best_mean:
                    best_mean, best_id = m, sid

        total = self.total_pulls
        rows: list[dict] = []
        for s in self.strategies:
            sid = s["id"]
            c = self.counts[sid]
            mean = (self.rewards[sid] / c) if c else 0.0
            if c == 0:
                ucb = None
            elif total > 0:
                ucb = mean + math.sqrt(2.0 * math.log(total) / c)
            else:
                ucb = mean
            rows.append({
                "id": sid,
                "name": s.get("name", sid),
                "pulls": c,
                "mean_reward": round(mean, 4),
                "ucb": None if ucb is None else round(ucb, 4),
                "is_best": sid == best_id,
            })

        rows.sort(key=lambda r: (-r["mean_reward"], -r["pulls"]))
        return rows

    # -- persistence ------------------------------------------------------- #

    def to_dict(self) -> dict:
        return {
            "strategies": self.strategies,
            "counts": self.counts,
            "rewards": self.rewards,
            "total_pulls": self.total_pulls,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Bandit":
        bandit = cls(list(data.get("strategies", [])))
        counts = data.get("counts") or {}
        rewards = data.get("rewards") or {}
        for s in bandit.strategies:
            sid = s["id"]
            bandit.counts[sid] = int(counts.get(sid, 0))
            bandit.rewards[sid] = float(rewards.get(sid, 0.0))
        bandit.total_pulls = int(data.get("total_pulls", sum(bandit.counts.values())))
        return bandit


# --------------------------------------------------------------------------- #
# simulation
# --------------------------------------------------------------------------- #

def simulate(bandit: Bandit, rounds: int, seed: int = 0,
             rates: dict | None = None) -> list[dict]:
    """Run ``rounds`` rounds against a Bandit, sampling Bernoulli rewards from
    each strategy's true rate. Returns a per-round history."""
    rates = dict(rates or DEFAULT_RATES)
    rng = random.Random(seed)
    history: list[dict] = []
    for i in range(int(rounds)):
        sid = bandit.select()
        rate = float(rates.get(sid, 0.5))
        reward = 1.0 if rng.random() < rate else 0.0
        bandit.update(sid, reward)
        history.append({"round": i + 1, "strategy": sid, "reward": reward})
    return history


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def _bandit_path() -> Path:
    return Path(os.environ.get("BUTTER_BANDIT", "bandit.json"))


def load_bandit(path: Path | None = None) -> Bandit:
    path = path or _bandit_path()
    if path.exists():
        try:
            return Bandit.from_dict(json.loads(path.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, KeyError, ValueError):
            pass
    return Bandit(DEFAULT_STRATEGIES)


def save_bandit(bandit: Bandit, path: Path | None = None) -> None:
    (path or _bandit_path()).write_text(
        json.dumps(bandit.to_dict(), indent=2) + "\n", encoding="utf-8"
    )


def _print_report(rows: list[dict]) -> None:
    if not rows:
        print("no strategies configured.")
        return
    for r in rows:
        mark = " <- best" if r["is_best"] else ""
        ucb = "-" if r["ucb"] is None else f"{r['ucb']:.4f}"
        print(f"  {r['id']:<24} pulls={r['pulls']:<5} mean={r['mean_reward']:.4f} "
              f"ucb={ucb}{mark}")


def cmd_bandit_run(args) -> int:
    bandit = load_bandit()
    history = simulate(bandit, args.rounds, seed=args.seed)
    save_bandit(bandit)
    rows = bandit.report()
    if getattr(args, "json", False):
        print(json.dumps({"rounds": len(history), "seed": args.seed,
                          "total_pulls": bandit.total_pulls, "strategies": rows},
                         indent=2))
    else:
        print(f"bandit run: {len(history)} round(s), seed={args.seed}")
        _print_report(rows)
    return 0


def cmd_bandit_report(args) -> int:
    bandit = load_bandit()
    rows = bandit.report()
    if getattr(args, "json", False):
        print(json.dumps({"total_pulls": bandit.total_pulls, "strategies": rows},
                         indent=2))
    else:
        print(f"bandit report — {bandit.total_pulls} pull(s)")
        _print_report(rows)
    return 0


def register(sub) -> None:
    p = sub.add_parser("bandit", help="strategy bandit (UCB1 multi-armed bandit)")
    sp = p.add_subparsers(dest="sub", metavar="SUB")

    r = sp.add_parser("run", help="simulate rounds with seeded rewards")
    r.add_argument("--rounds", type=int, default=100)
    r.add_argument("--seed", type=int, default=0)
    r.add_argument("--json", action="store_true")
    r.set_defaults(func=cmd_bandit_run)

    rep = sp.add_parser("report", help="report current bandit state")
    rep.add_argument("--json", action="store_true")
    rep.set_defaults(func=cmd_bandit_report)
