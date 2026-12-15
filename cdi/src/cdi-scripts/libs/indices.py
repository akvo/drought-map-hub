# -*- coding: utf-8 -*-
"""CDP-3: derive one index value per 0.05-degree cell from CDP-2's regridded
raw fields.

Pure array functions (arrays in -> array out) plus the SPI accumulation helper.
Each index has its definition in exactly one place, so NDMC's later answers
change this module (or config), never the callers. CDP-4 then standardises and
percentiles these values against the stored baseline.

    SPI  : gamma SPI-3 z-score      (reuses the NDMC toolkit's gamma fit)
    SM   : weighted root-zone SM    (RootZone2 weights, from config)
    EVI2 : scale-removed EVI2        (area-mean + QC mask already done in CDP-2)
    ESI  : ET/PET ratio (provisional, pending NDMC; isolated behind derive_esi)
"""
import numpy as np

from libs.spi_calculations import calculate_monthly_spi

NODATA = -9999.0


def spi3_accumulate(monthly, accumulation=3):
    """Trailing N-month precipitation sums along the time axis (axis 0).

    ``monthly`` is (n_months, lat, lon). Returns the same shape; the first
    ``accumulation - 1`` months have no full window and come back as NODATA.
    A window with any NODATA month is NODATA (a partial sum is not an SPI-3
    total). The caller slices these by calendar month before derive_spi.
    """
    arr = np.asarray(monthly, dtype="float64")
    if arr.ndim != 3:
        raise ValueError("monthly must be (n_months, lat, lon)")
    n = arr.shape[0]
    out = np.full(arr.shape, NODATA, dtype="float64")
    valid = arr != NODATA
    for t in range(accumulation - 1, n):
        window = arr[t - accumulation + 1:t + 1]
        wvalid = valid[t - accumulation + 1:t + 1].all(axis=0)
        out[t] = np.where(wvalid, window.sum(axis=0), NODATA)
    return out


def derive_spi(accum_series):
    """SPI z-scores for a stack of 3-month accumulations of ONE calendar month.

    ``accum_series`` is (n_years, lat, lon): each year's 3-month precip total
    ending in the same calendar month. Reuses the NDMC toolkit's gamma fit
    (zero-rain mixed term, Phi-inverse) per pixel (CDP-3 D-1). Returns
    (n_years, lat, lon) z-scores, NODATA where masked.

    ponytail: fit and transform the SAME stack (what the NDMC toolkit does), so
    the gamma is fit over whatever history is passed. A frozen out-of-sample
    baseline-window fit (CDP-4 D-2) is a later refinement; in-sample SPI is
    correct and matches the NDMC code we validate against.
    """
    arr = np.asarray(accum_series, dtype="float64")
    if arr.ndim != 3:
        raise ValueError("accum_series must be (n_years, lat, lon)")
    return np.asarray(calculate_monthly_spi(arr), dtype="float64")


def derive_sm(layers, weights):
    """Weighted root-zone soil moisture = sum(weight_i * layer_i).

    ``layers`` is a list of 2-D arrays (the FLDAS 0-10/10-40/40-100 cm layers);
    ``weights`` the RootZone2 weights (config, e.g. [0.1, 0.3, 0.6]). A cell is
    NODATA if any layer is NODATA there.
    """
    if len(layers) != len(weights):
        raise ValueError("layers and weights must have equal length")
    stack = np.stack([np.asarray(a, dtype="float64") for a in layers])
    w = np.asarray(weights, dtype="float64").reshape(-1, 1, 1)
    valid = (stack != NODATA).all(axis=0)
    return np.where(valid, (stack * w).sum(axis=0), NODATA)


def derive_evi2(evi2_raw, qc=None, scale=10000.0, fill=-15000.0):
    """EVI2 index: remove the x10000 scale; fill / NODATA -> NODATA.

    The area-mean and the pixel-reliability mask are already applied in CDP-2
    (fetch_viirs), so ``qc`` is accepted only for API parity and used solely
    when provided (0 good, 1 marginal kept). Output is dimensionless (-1..1).
    """
    arr = np.asarray(evi2_raw, dtype="float64")
    out = np.where((arr <= fill) | (arr == NODATA), NODATA, arr / scale)
    if qc is not None:
        out = np.where(np.isin(np.asarray(qc), (0, 1)), out, NODATA)
    return out


def derive_esi(et, pet):
    """ESI = actual ET / potential ET from ERA5(-Land) monthly means.

    PROVISIONAL (CDP-3 OQ-1, pending NDMC). ERA5 signs evaporation negative, so
    both ``e`` and ``pev`` are <= 0 for real evaporation; flip to positive mm
    (monthly-mean per-day m x1000). A cell with PET <= 0 (raw pev >= 0) or any
    NODATA input is NODATA. The whole formula lives here so NDMC's answer
    replaces exactly this function.
    """
    e = np.asarray(et, dtype="float64")
    p = np.asarray(pet, dtype="float64")
    et_mm = -e * 1000.0
    pet_mm = -p * 1000.0
    valid = (e != NODATA) & (p != NODATA) & (pet_mm > 0.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = np.where(valid, et_mm / pet_mm, NODATA)
    return np.where(np.isfinite(ratio), ratio, NODATA)


if __name__ == "__main__":  # ponytail: one runnable self-check for the math
    # SM: weighted sum, nodata propagation.
    sm = derive_sm([np.array([[1.0, NODATA]]), np.array([[2.0, 2.0]]),
                    np.array([[3.0, 3.0]])], [0.1, 0.3, 0.6])
    assert abs(sm[0, 0] - (0.1 + 0.6 + 1.8)) < 1e-9 and sm[0, 1] == NODATA

    # EVI2: scale removed, fill -> nodata, qc masks bad pixels.
    ev = derive_evi2(np.array([[5000.0, -15000.0, 8000.0]]),
                     qc=np.array([[0, 0, 3]]))
    assert ev[0, 0] == 0.5 and ev[0, 1] == NODATA and ev[0, 2] == NODATA

    # ESI: sign flip + units; pev>=0 -> nodata.
    esi = derive_esi(np.array([[-0.002, -0.002]]), np.array([[-0.004, 0.004]]))
    assert abs(esi[0, 0] - 0.5) < 1e-9 and esi[0, 1] == NODATA

    # SPI-3 accumulation: trailing 3-month sums, first two months nodata.
    acc = spi3_accumulate(np.array([[[1.0]], [[2.0]], [[3.0]], [[4.0]]]))
    assert acc[0, 0, 0] == NODATA and acc[1, 0, 0] == NODATA
    assert acc[2, 0, 0] == 6.0 and acc[3, 0, 0] == 9.0

    # SPI z: a flat positive series gives finite z near 0 for the mean year.
    z = derive_spi(np.array([[[10.0]], [[20.0]], [[30.0]], [[40.0]], [[25.0]]]))
    assert z.shape == (5, 1, 1) and np.isfinite(z[-1, 0, 0])
    print("indices.py self-check OK")
