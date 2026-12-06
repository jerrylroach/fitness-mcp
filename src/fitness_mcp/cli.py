"""Command line: `fitness-cli chart|list|generate`."""

from __future__ import annotations

import argparse
from pathlib import Path

from . import service


def render_chart(out: str | Path, data_dir=None, ftp: float | None = None, days: int | None = None):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    series = service.load_series(data_dir, ftp, days)
    if not series:
        raise SystemExit("no activities found")
    x = [d.day for d in series]
    fig, (ax, ax2) = plt.subplots(
        2, 1, figsize=(10, 6.2), sharex=True, height_ratios=[3, 1.4], constrained_layout=True
    )
    ax.bar(x, [d.tss for d in series], color="#c9d3e0", width=0.8, label="Daily TSS")
    ax.plot(x, [d.ctl for d in series], color="#1f5fbf", lw=2.4, label="Fitness (CTL)")
    ax.plot(x, [d.atl for d in series], color="#d9541e", lw=1.6, label="Fatigue (ATL)")
    ax.set_ylabel("Load (TSS/day)")
    ax.set_title("Training load (synthetic data)", loc="left", fontweight="bold")
    ax.legend(loc="upper left", frameon=False, ncols=3)
    tsb = [d.tsb for d in series]
    ax2.fill_between(
        x, tsb, 0, where=[v >= 0 for v in tsb], interpolate=True, color="#2a9d6f", alpha=0.6
    )
    ax2.fill_between(
        x, tsb, 0, where=[v < 0 for v in tsb], interpolate=True, color="#b0413e", alpha=0.6
    )
    ax2.axhline(0, color="#555", lw=0.8)
    ax2.set_ylabel("Form (TSB)")
    for a in (ax, ax2):
        a.spines[["top", "right"]].set_visible(False)
        a.grid(axis="y", alpha=0.25)
    fig.autofmt_xdate()
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=140)
    plt.close(fig)
    return out


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="fitness-cli", description=__doc__)
    p.add_argument("--data", help="activity directory (default: bundled synthetic samples)")
    p.add_argument("--ftp", type=float, help="FTP in watts (default 250)")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("chart", help="render a CTL/ATL/TSB chart PNG")
    c.add_argument("--out", default="training-load.png")
    c.add_argument("--days", type=int)
    sub.add_parser("list", help="print activities")
    g = sub.add_parser("generate", help="regenerate seeded synthetic sample data")
    g.add_argument("--out", default="data/samples")
    args = p.parse_args(argv)

    if args.cmd == "chart":
        print(render_chart(args.out, args.data, args.ftp, args.days))
    elif args.cmd == "list":
        for r in service.list_activities(args.data, args.ftp, limit=1000):
            print(
                f"{r['id']:<22} {r['duration_min']:>6.0f} min  NP {r['np_w']:>3}  "
                f"IF {r['if']:.2f}  TSS {r['tss']:>5.1f}"
            )
    else:
        from .synth import generate

        print(f"wrote {len(generate(args.out))} rides to {args.out}")


if __name__ == "__main__":
    main()
