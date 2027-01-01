"""Fast Holt-Winters Triple Exponential Smoothing (T.S.E) using pure NumPy (no SciPy)."""

from __future__ import annotations

import numpy as np


def _nelder_mead(func, x0: np.ndarray, max_fev: int = 80, step: float = 0.12) -> tuple[np.ndarray, float]:
    """Compact pure-NumPy Nelder-Mead simplex minimizer for 3D (alpha, beta, gamma)."""
    n = len(x0)
    simplex = np.empty((n + 1, n), dtype=np.float64)
    simplex[0] = x0
    for i in range(n):
        pt = x0.copy()
        pt[i] = np.clip(pt[i] + (step if pt[i] + step <= 1.0 else -step), 0.0, 1.0)
        simplex[i + 1] = pt

    fvals = np.array([func(p) for p in simplex], dtype=np.float64)
    fev = n + 1

    while fev < max_fev:
        order = np.argsort(fvals)
        simplex = simplex[order]
        fvals = fvals[order]

        if (fvals[-1] - fvals[0]) < 1e-6:
            break

        centroid = np.mean(simplex[:-1], axis=0)
        # Reflection
        xr = centroid + (centroid - simplex[-1])
        fr = func(xr)
        fev += 1

        if fvals[0] <= fr < fvals[-2]:
            simplex[-1], fvals[-1] = xr, fr
            continue

        if fr < fvals[0]:
            # Expansion
            xe = centroid + 2.0 * (xr - centroid)
            fe = func(xe)
            fev += 1
            if fe < fr:
                simplex[-1], fvals[-1] = xe, fe
            else:
                simplex[-1], fvals[-1] = xr, fr
            continue

        # Contraction
        xc = centroid + 0.5 * (simplex[-1] - centroid)
        fc = func(xc)
        fev += 1
        if fc < fvals[-1]:
            simplex[-1], fvals[-1] = xc, fc
            continue

        # Shrink
        for i in range(1, n + 1):
            simplex[i] = simplex[0] + 0.5 * (simplex[i] - simplex[0])
            fvals[i] = func(simplex[i])
            fev += 1

    best_idx = int(np.argmin(fvals))
    return simplex[best_idx], float(fvals[best_idx])


class HoltWinters:
    """Holt-Winters additive triple exponential smoothing."""

    def __init__(self, series, season_len, alpha, beta, gamma, npredict):
        self.series = np.asarray(series, dtype=np.float64)
        self.season_len = max(1, int(season_len))
        self.alpha = float(alpha)
        self.beta = float(beta)
        self.gamma = float(gamma)
        self.npredict = max(0, int(npredict))

    def _initial_trend(self, series: np.ndarray) -> float:
        s = self.season_len
        if len(series) < 2 * s:
            if len(series) >= 2:
                return float((series[-1] - series[0]) / (len(series) - 1))
            return 0.0
        return float(np.mean((series[s : 2 * s] - series[:s]) / s))

    def _initial_seasonal(self, series: np.ndarray) -> np.ndarray:
        s = self.season_len
        n_seasons = len(series) // s
        if n_seasons < 1:
            return np.zeros(s, dtype=np.float64)
        trimmed = series[: n_seasons * s].reshape(n_seasons, s)
        season_averages = trimmed.mean(axis=1, keepdims=True)
        return (trimmed - season_averages).mean(axis=0).copy()

    def _fit_fast(self, arr: np.ndarray, initial_seasonal=None, initial_trend=None):
        n = len(arr)
        alpha, beta, gamma = self.alpha, self.beta, self.gamma
        s = self.season_len

        seasonals = self._initial_seasonal(arr) if initial_seasonal is None else initial_seasonal.copy()
        smooth = float(arr[0])
        trend = self._initial_trend(arr) if initial_trend is None else float(initial_trend)

        predictions = np.empty(n, dtype=np.float64)
        predictions[0] = smooth

        one_m_a, one_m_b, one_m_g = 1.0 - alpha, 1.0 - beta, 1.0 - gamma
        for i in range(1, n):
            val = float(arr[i])
            idx = i % s
            seasonal = seasonals[idx]
            prev_smooth = smooth
            smooth = alpha * (val - seasonal) + one_m_a * (prev_smooth + trend)
            trend = beta * (smooth - prev_smooth) + one_m_b * trend
            new_seasonal = gamma * (val - smooth) + one_m_g * seasonal
            seasonals[idx] = new_seasonal
            predictions[i] = smooth + trend + new_seasonal

        self.trend_ = trend
        self.smooth_ = smooth
        self.seasonals_ = seasonals
        self.predictions_ = predictions
        return predictions, seasonals, smooth, trend

    def fit(self, series=None):
        arr = self.series if series is None else np.asarray(series, dtype=np.float64)
        preds, seas, sm, tr = self._fit_fast(arr)
        return preds.tolist(), seas.tolist(), sm, tr

    def predict(self) -> list[float]:
        preds_arr, seasonals, smooth, trend = self._fit_fast(self.series)
        n = len(self.series)
        if self.npredict <= 0:
            return preds_arr.tolist()
        m = np.arange(1, self.npredict + 1, dtype=np.float64)
        idx = np.arange(n, n + self.npredict) % self.season_len
        forecast = smooth + m * trend + seasonals[idx]
        return np.concatenate([preds_arr, forecast]).tolist()


def linspace(start, stop, n):
    h = (stop - start) / n
    return [start + h * i for i in range(n + 1)]


def parameters(series, season_len, itr, n_p):
    """Optimize (alpha, beta, gamma) and forecast `n_p` future steps using pure NumPy."""
    series_list = list(series)
    arr = np.asarray(series_list, dtype=np.float64)
    s = max(1, min(int(season_len), max(1, len(arr) // 2)))

    n_seasons = len(arr) / s
    n_train = max(1, int(n_seasons) - 1) if int(n_seasons) == n_seasons else max(1, int(n_seasons))

    split = n_train * s
    if split >= len(arr) or split < s:
        split = max(s, int(len(arr) * 0.8))

    train = arr[:split]
    test = arr[split:]
    n_test = len(test)

    if n_test == 0:
        alp, bet, gam = 0.3, 0.1, 0.3
    else:
        hw_init = HoltWinters(train, s, 0.5, 0.5, 0.5, n_test)
        init_seasonal = hw_init._initial_seasonal(train)
        init_trend = hw_init._initial_trend(train)
        m_test = np.arange(1, n_test + 1, dtype=np.float64)
        idx_test = np.arange(len(train), len(train) + n_test) % s

        def objective(params):
            a, b, g = params
            if a < 0.0 or a > 1.0 or b < 0.0 or b > 1.0 or g < 0.0 or g > 1.0:
                return 1e30
            hw = HoltWinters(train, s, a, b, g, n_test)
            _, seas, sm, tr = hw._fit_fast(train, init_seasonal, init_trend)
            diff = (sm + m_test * tr + seas[idx_test]) - test
            return float(np.sqrt(np.mean(diff * diff)))

        coarse_vals = (0.1, 0.35, 0.65, 0.9)
        best_err = float("inf")
        best_p = (0.35, 0.1, 0.35)
        for a in coarse_vals:
            for b in coarse_vals:
                for g in coarse_vals:
                    err = objective((a, b, g))
                    if err < best_err:
                        best_err = err
                        best_p = (a, b, g)

        max_fev = max(40, int(itr) * 4)
        opt_x, opt_err = _nelder_mead(objective, np.array(best_p, dtype=np.float64), max_fev=max_fev)
        if opt_err < best_err:
            alp, bet, gam = [float(np.clip(v, 0.0, 1.0)) for v in opt_x]
        else:
            alp, bet, gam = best_p

    final_model = HoltWinters(
        series=arr, season_len=s, alpha=alp, beta=bet, gamma=gam, npredict=max(0, int(n_p))
    )
    full_pred = final_model.predict()
    xx = full_pred[len(arr) :]
    series_list.extend(xx)
    return alp, bet, gam, xx, series_list
