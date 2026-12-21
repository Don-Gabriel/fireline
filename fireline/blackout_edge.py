"""Estimate a moving perimeter using already available Blackout observations.

Each direction has a distribution over offsets from a wind-displaced circle.
The resulting arrival probabilities share that distribution at every horizon.
Distances are in grid cells. One step is ten minutes.
"""
import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.special import ndtr, softmax


SECTORS = 512
OFFSETS = np.arange(-10., 10.01, .25)
SPEED = .48
DRIFT = .03
HOT_STEPS = 5


def _sector(x, y):
    return np.arctan2(y, x) * (SECTORS / (2 * np.pi)) % SECTORS


def _posterior(reports, shifts, dx, dy, burnable):
    """Accumulate weighted log likelihoods for a locally displaced fire edge."""
    step = len(shifts) - 1
    event = reports.event_step.to_numpy(dtype=int)
    idx = reports.idx.to_numpy(dtype=int)
    # Align each reading with the wind up to measurement time, even for late packets.
    x = dx.ravel()[idx] - shifts[event, 0]
    y = dy.ravel()[idx] - shifts[event, 1]
    radius = np.hypot(x, y)
    distance = radius - SPEED * event
    weight = np.sqrt(reports.weight.to_numpy(float)) * np.exp((event - step) / 10.)
    keep = (np.abs(distance) < 15) & (weight > .03) & burnable.ravel()[idx]
    if not np.any(keep & (event >= step - 6)):
        return None

    # Wind accelerates the downwind side of the hot band and slows the other side.
    start = np.maximum(event - HOT_STEPS, 0)
    moved = shifts[event] - shifts[start]
    advance = (moved[:, 0] * x + moved[:, 1] * y) / np.maximum(1, radius)
    width = np.clip(SPEED * (event - start) + advance, .4, 5.)
    sector = _sector(x, y).astype(int) % SECTORS
    hot = reports.heat.to_numpy(float) > .56
    log_mass = np.zeros((SECTORS, OFFSETS.size))
    indices = np.flatnonzero(keep)
    # Bound temporary memory even if one source sends a large burst.
    for first in range(0, len(indices), 4096):
        i = indices[first:first+4096]
        d = distance[i, None] - OFFSETS
        active = ndtr(-d / 1.2) - ndtr((-d - width[i, None]) / 1.2)
        # Both a false alarm and a missed detection remain possible at every offset.
        chance = .08 + .72 * active
        evidence = np.where(hot[i, None], np.log(chance / .08), np.log((1 - chance) / .92))
        np.add.at(log_mass, sector[i], weight[i, None] * evidence)

    # Share support over roughly three cells of arc. Wrap across the angle seam.
    sigma = 3 * SECTORS / (2 * np.pi * SPEED * step)
    support = gaussian_filter1d(log_mass, sigma, axis=0, mode="wrap")
    spread = 2.6 * np.sqrt(step / 42.)
    return softmax(support * (np.sqrt(2 * np.pi) * sigma) - .5 * (OFFSETS / spread)**2, axis=1)


def estimate(reports, weather, dx, dy, burnable):
    """Return four probability grids, or None without recent usable edge reports."""
    step = len(weather) - 1
    shifts = np.vstack((np.zeros(2), weather[:step, :2].cumsum(axis=0))) * DRIFT
    posterior = _posterior(reports, shifts, dx, dy, burnable)
    if posterior is None:
        return None
    x, y = dx - shifts[-1, 0], dy - shifts[-1, 1]
    angle = _sector(x, y) - .5
    left = np.floor(angle).astype(int)
    frac = (angle - left)[..., None]
    mass = posterior[left % SECTORS] * (1 - frac) + posterior[(left + 1) % SECTORS] * frac
    radius = np.hypot(x, y)
    u, v = weather[-3:, :2].mean(axis=0)
    speed = np.clip(SPEED + DRIFT * (x*u + y*v) / np.maximum(1, radius), .15, .9)

    def affected(horizon):
        ahead = SPEED * step + speed * horizon - radius
        cdf = ndtr((ahead[..., None] + OFFSETS) / 1.4)
        return np.clip((mass * cdf).sum(axis=-1), 0., 1.)

    now = affected(0)
    p = np.stack([now - affected(-HOT_STEPS), now, affected(3) - now, affected(6) - now])
    p[:, (dx == 0) & (dy == 0)] = np.array([[0.], [1.], [0.], [0.]])
    return p * burnable
