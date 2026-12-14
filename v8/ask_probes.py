"""The model's checks as the posterior's probes and readouts (§7 sections 7 and 8), on the likelihood's own reading.

A check at case hour t reads the body at t - delay_h (§9 rule 2) with the inputs at that time.  Continuous: the
predicted value μ and dμ/dy; the reading scatters on the noise's own scale, so with ``noise.on: log`` the probe
reads ln μ (d ln μ = dμ / μ) with the noise scale as its sd, with ``linear`` μ with the spread at μ.  Binary: the
probability p, the levels (1 - p, p).  Ordinal: the latent score η, the levels' probabilities at η.  A prediction
that cannot be computed gives None (the posterior lists it by name).
"""
from __future__ import annotations

import math
from typing import Callable, Mapping, Sequence

import numpy as np

from . import likelihood as lk
from . import posterior
from .laplace_glue import input_vector


def predict(c, o, y, present, inputs: Mapping, t: float) -> lk.Prediction:
    st = lk.State(c, y, present, input_vector(c, inputs), slopes=True, t=t)
    return lk.predict(o, st)


def probe(c, o, t: float, inputs_at: Callable[[float], Mapping]) -> posterior.Probe:
    ts = lk.state_time(o, t)
    inputs = inputs_at(ts)

    def readout(y, present):
        pred = predict(c, o, y, present, inputs, ts)
        if not pred.ok or pred.slope is None:
            return None
        slope = np.asarray(pred.slope, dtype=float)
        if o.kind == "continuous" and o.noise.on == "log":
            return math.log(pred.value), slope / pred.value
        return float(pred.value), slope

    if o.kind == "continuous":
        if o.noise.on == "log":
            return posterior.Probe(o.id, ts, readout, noise_sd=lambda m: o.noise.scale)
        return posterior.Probe(o.id, ts, readout, noise_sd=lambda m: lk._sigma(o, m)[0])
    if o.kind == "binary":
        return posterior.Probe(o.id, ts, readout, levels=lambda m: np.array([1.0 - m, m]))
    return posterior.Probe(o.id, ts, readout, levels=lambda m: np.exp(lk.level_logprobs(o, m)))


def readout(c, obs: Sequence, inputs_at: Callable[[float], Mapping]):
    """For ``posterior.marginals``: (names, values, d values / d y) of the given checks at a state time; a check whose
    prediction fails gives nan and a zero row (listed by the caller from ``failed``)."""
    failed: dict[str, str] = {}

    def read(t, y, present):
        vals, rows = [], []
        inputs = inputs_at(t)
        for o in obs:
            pred = predict(c, o, y, present, inputs, t)
            if pred.ok and pred.slope is not None:
                vals.append(float(pred.value))
                rows.append(np.asarray(pred.slope, dtype=float))
            else:
                failed[f"{o.id} @ {t:g} h"] = pred.problem or "没有斜率"
                vals.append(math.nan)
                rows.append(np.zeros(c.n))
        return [o.id for o in obs], np.array(vals), np.array(rows).reshape(len(obs), c.n)
    return read, failed
