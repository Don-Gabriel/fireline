"""Draw the end state of one scenario under each strategy, side by side.

    python scripts/render_compare.py --seed 3 --condition severe
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fireline.env import FirelineEnv                      # noqa: E402
from fireline.mincut import MinCutContainment             # noqa: E402
from fireline.policies import NearestFlame, NoIntervention  # noqa: E402
from fireline.realdata import SITES                       # noqa: E402
from fireline.scenarios import CONDITIONS, REAL_CONDITIONS, make_real_scenario, make_scenario  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=3)
    ap.add_argument("--condition", default=None, choices=CONDITIONS + REAL_CONDITIONS)
    ap.add_argument("--site", default=None, choices=list(SITES), help="real Nilgiris site instead of generated terrain")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    args.condition = args.condition or ("worst_days" if args.site else "severe")

    fig, axes = plt.subplots(1, 3, figsize=(16.5, 6.2), constrained_layout=True)
    for ax, pol in zip(axes, (NoIntervention(), NearestFlame(), MinCutContainment())):
        sc = (make_real_scenario(args.site, args.seed, args.condition) if args.site
              else make_scenario(args.seed, args.condition))
        env = FirelineEnv(sc)
        m = env.run(pol)
        land, sim = sc.land, env.sim
        ax.imshow(land.density, cmap="Greens", vmin=0, vmax=1.3, interpolation="nearest")
        ax.contour(land.elevation, levels=8, colors="k", linewidths=0.3, alpha=0.35)
        ax.imshow(np.ma.masked_where(land.burnable, np.ones(land.burnable.shape)), cmap="Blues", vmin=0, vmax=1.4,
                  interpolation="nearest")
        ax.imshow(np.ma.masked_invalid(np.where(sim.burned, sim.ign, np.nan)), cmap="inferno_r", vmin=0,
                  vmax=sc.steps * 10, interpolation="nearest")
        for mask, colour, marker, label in ((sim.treated, "#00c8ff", "s", "fireline built"),
                                            (np.isfinite(sim.extinguished_at), "white", "x", "extinguished")):
            rr, cc = np.nonzero(mask)
            if rr.size:
                ax.scatter(cc, rr, c=colour, marker=marker, s=16, linewidths=0.9, label=label,
                           edgecolors="k" if marker == "s" else None)
        vr, vc = np.nonzero(land.value > (5 if args.site else 1))
        ax.scatter(vc, vr, c="none", edgecolors="magenta", marker="s", s=30, linewidths=1.0, label="settlement")
        ir, ic = sc.ignitions[0]
        ax.scatter([ic], [ir], c="red", marker="*", s=130, edgecolors="k", label="ignition")
        for u in env.units:
            ax.scatter([u.pos[1]], [u.pos[0]], c="yellow", marker="^" if u.spec.air else "o", s=40, edgecolors="k")
        ws, wf, _ = sc.weather.at(0)
        to = np.deg2rad(wf + 180.0)
        ax.arrow(5, 5, 4 * np.sin(to), -4 * np.cos(to), color="k", width=0.25, head_width=1.6)
        ax.set_title(f"{pol.name}\nfinal {m['final_ha']:.0f} ha, "
                     f"{'contained at %d min' % m['containment_min'] if m['contained'] else 'NOT contained'}, "
                     f"{m['actions']} actions, {m['travel_km']:.1f} km", fontsize=10)
        ax.set_xticks([]); ax.set_yticks([])
        ax.set_xlim(-0.5, land.grid.cols - 0.5); ax.set_ylim(land.grid.rows - 0.5, -0.5)
    axes[0].legend(loc="lower right", fontsize=7, framealpha=0.9)
    where = f"real terrain, {args.site}" if args.site else "stand-in terrain"
    fig.suptitle(f"Scenario {sc.name} ({where}): wind {ws:.1f} m/s from {wf:.0f} deg, "
                 f"dispatch after {sc.dispatch_delay * 10} min", fontsize=11)
    out = Path(args.out or f"outputs/compare_{args.site + chr(95) if args.site else chr(0)[:0]}{args.condition}_{args.seed}.png")
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=110)
    print(out)


if __name__ == "__main__":
    main()
