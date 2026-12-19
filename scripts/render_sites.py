"""Draw the real sites: elevation, land cover, and the layers we derive from them.

    python scripts/render_sites.py            ->  outputs/real_sites.png
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import ListedColormap, LightSource

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fireline.realdata import COVER_NAMES, SITES, load_terrain, real_landscape  # noqa: E402
from fireline.scenarios import _site                                            # noqa: E402

COVER_COLOURS = ["#1b7837", "#c2a560", "#d9ef8b", "#f4a6c0", "#d73027", "#bdbdbd", "#2b6cb0", "#66c2a5"]


def main() -> None:
    sites = list(SITES)
    fig, axes = plt.subplots(len(sites), 4, figsize=(15, 3.75 * len(sites)), constrained_layout=True)
    for row, site in zip(axes, sites):
        t, land = load_terrain(site), real_landscape(site)
        base = _site(site)[5]
        e = t["elevation"]
        shade = LightSource(azdeg=315, altdeg=45).shade(e, cmap=plt.cm.terrain, vert_exag=2, dx=100, dy=100, blend_mode="soft")
        row[0].imshow(shade)
        row[0].contour(e, levels=8, colors="k", linewidths=0.3, alpha=0.5)
        row[0].set_title(f"{site}: elevation {e.min():.0f} to {e.max():.0f} m", fontsize=10)
        row[1].imshow(np.argmax(t["cover"], axis=0), cmap=ListedColormap(COVER_COLOURS), vmin=-0.5, vmax=7.5, interpolation="nearest")
        row[1].set_title("land cover (largest class per cell)", fontsize=10)
        im = row[2].imshow(np.where(land.burnable, land.density, np.nan), cmap="YlGn", vmin=0, vmax=0.9)
        row[2].set_title("vegetation density (derived)", fontsize=10)
        fig.colorbar(im, ax=row[2], shrink=0.75)
        im = row[3].imshow(land.moisture, cmap="BrBG", vmin=0.04, vmax=0.20)
        row[3].contour(land.value, levels=[5.0], colors="red", linewidths=1.0)
        row[3].plot(base[1], base[0], marker="*", color="yellow", markeredgecolor="k", markersize=14)
        row[3].set_title("fuel moisture (derived); red = settlement, star = station", fontsize=10)
        fig.colorbar(im, ax=row[3], shrink=0.75)
        for ax in row:
            ax.set_xticks([]); ax.set_yticks([])
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in COVER_COLOURS]
    fig.legend(handles, COVER_NAMES, loc="outside lower center", ncol=8, fontsize=9, frameon=False)
    out = Path("outputs/real_sites.png")
    out.parent.mkdir(exist_ok=True)
    fig.savefig(out, dpi=95)
    print(out)


if __name__ == "__main__":
    main()
