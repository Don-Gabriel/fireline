"""Fixed mission constants and the tunable fuel-bed parameters.

The grid constants come straight from the problem statement (PS1_1.pdf):
64 x 64 cells, 100 m per cell, one simulation step = 10 minutes.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class GridSpec:
    rows: int = 64
    cols: int = 64
    cell_m: float = 100.0   # metres per cell (problem statement)
    dt_min: float = 10.0    # minutes per simulation step (problem statement)

    @property
    def shape(self) -> tuple[int, int]:
        return (self.rows, self.cols)

    @property
    def cell_ha(self) -> float:
        return (self.cell_m * self.cell_m) / 10_000.0


@dataclass(frozen=True)
class Spotting:
    """Ember spotting: an intense fire throws firebrands downwind, which can jump a control line.

    Form (from the Albini model as restated in the level-set solver documentation):
        fireline intensity  I = heat * fuel_load * R          (Byram; kW/m, R in m/s)
        lofting height      Hz = 12.2 * I^(1/3)               (m)
        flight time         t = Hz / v_term
        landing distance    d = wind_speed * t
    Embers are only launched above i_min; the same documentation's intensity table puts the
    start of spotting at 500 kW/m. Every value below is an ASSUMPTION to be calibrated: the
    mission data does not give fuel load, heat content or ember size.
    """
    i_min: float = 500.0        # kW/m
    heat: float = 18_000.0      # kJ/kg
    fuel_load: float = 1.0      # kg/m2 at vegetation density 1.0
    v_term: float = 5.0         # m/s, firebrand fall speed
    p_launch: float = 0.3       # chance that a newly burning intense cell throws an ember that lands alight
    dist_sigma: float = 0.3     # log-normal scatter of landing distance
    angle_sd_deg: float = 10.0  # scatter of direction around downwind


@dataclass(frozen=True)
class FuelBed:
    """Parameters of the reduced Rothermel-form spread model.

    The *functional forms* in physics.py are Rothermel (1972) and Anderson (1983).
    The *values* below are not taken from a fuel-model table: they are starting
    assumptions, and are meant to be calibrated against the historical wildfire data
    supplied by the organisers. Every one is exposed so the calibration can move it.
    """
    sigma: float = 1500.0       # fuel surface-area-to-volume ratio, 1/ft        (assumption)
    beta_ratio: float = 1.0     # packing ratio / optimum packing ratio          (assumption)
    r_ref: float = 1.0          # no-wind, no-slope spread of dry full-density fuel, m/min (assumption)
    density_exp: float = 1.0    # how strongly vegetation density scales spread   (assumption)
    m_ext: float = 0.30         # moisture of extinction, fraction                (assumption)
    waf: float = 0.4            # wind adjustment factor: 10 m wind -> midflame, open ground (assumption)
    canopy_waf_ratio: float = 0.4   # under closed tree canopy the midflame wind is this share of the open value,
                                    # i.e. 0.16 of the 10 m wind. Sheltered factors of 0.1 to 0.2 are the range
                                    # given for forest stands (Albini and Baughman 1979; Andrews 2012). ASSUMPTION.
    max_lb: float = 6.0         # numerical cap on the ellipse length-to-breadth ratio
