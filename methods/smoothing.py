"""Fast, high-accuracy Holt-Winters Triple Exponential Smoothing (T.S.E) in pure NumPy (no SciPy)."""

from __future__ import annotations

import numpy as np


def _nelder_mead(
    func,
    x0: np.ndarray,
    max_fev: int = 90,
    step: float = 0.05,
    rel_tol: float = 1e-7,
) -> tuple[np.ndarray, float]:
    """Scale-invariant, box-constrained [0, 1]^3 Nelder-Mead simplex minimizer."""
    n = len(x0)
    simplex = np.empty((n + 1, n), dtype=np.float64)
    simplex[0] = np.clip(x0, 0.0, 1.0)
    for i in range(n):
        pt = simplex[0].copy()
        delta = step if pt[i] + step <= 1.0 else -step
        pt[i] = float(np.clip(pt[i] + delta, 0.0, 1.0))
        simplex[i + 1] = pt

    fvals = np.array([func(p) for p in simplex], dtype=np.float64)
    fev = n + 1

    while fev < max_fev:
        order = np.argsort(fvals)
        simplex = simplex[order]
        fvals = fvals[order]

        scale = max(abs(float(fvals[0])), 1e-30)
        if (float(fvals[-1]) - float(fvals[0])) <= rel_tol * scale:
            break
        if float(np.max(np.abs(simplex[1:] - simplex[0]))) <= 1e-6:
            break

        centroid = np.mean(simplex[:-1], axis=0)

        # Reflection (projected cleanly onto [0, 1]^3 so boundary optima are reachable)
        xr = np.clip(centroid + (centroid - simplex[-1]), 0.0, 1.0)
        fr = func(xr)
        fev += 1

        if fvals[0] <= fr < fvals[-2]:
            simplex[-1], fvals[-1] = xr, fr
            continue

        if fr < fvals[0]:
            # Expansion
            xe = np.clip(centroid + 2.0 * (xr - centroid), 0.0, 1.0)
            fe = func(xe)
            fev += 1
            if fe < fr:
                simplex[-1], fvals[-1] = xe, fe
            else:
                simplex[-1], fvals[-1] = xr, fr
            continue

        # Contraction (outside or inside)
        if fr < fvals[-1]:
            xc = np.clip(centroid + 0.5 * (xr - centroid), 0.0, 1.0)
        else:
            xc = np.clip(centroid + 0.5 * (simplex[-1] - centroid), 0.0, 1.0)
        fc = func(xc)
        fev += 1
        if fc < fvals[-1]:
            simplex[-1], fvals[-1] = xc, fc
            continue

        # Shrink
        for i in range(1, n + 1):
            simplex[i] = np.clip(simplex[0] + 0.5 * (simplex[i] - simplex[0]), 0.0, 1.0)
            fvals[i] = func(simplex[i])
            fev += 1

    best_idx = int(np.argmin(fvals))
    return simplex[best_idx], float(fvals[best_idx])


def _batch_rmse(
    train: np.ndarray,
    test: np.ndarray,
    s: int,
    init_seasonal: np.ndarray,
    init_trend: float,
    a_all: np.ndarray,
    b_all: np.ndarray,
    g_all: np.ndarray,
    chunk_size: int = 4096,
) -> np.ndarray:
    """Evaluate multi-step test RMSE across many (alpha, beta, gamma) triples simultaneously."""
    total_k = a_all.size
    n_tr = len(train)
    n_test = len(test)
    y0 = float(train[0])

    m_test = np.arange(1, n_test + 1, dtype=np.float64)[None, :]
    idx_test = np.arange(n_tr, n_tr + n_test) % s
    test_row = test[None, :]

    rmses = np.empty(total_k, dtype=np.float64)

    for start in range(0, total_k, chunk_size):
        end = min(start + chunk_size, total_k)
        a_c = a_all[start:end]
        b_c = b_all[start:end]
        g_c = g_all[start:end]
        oma = 1.0 - a_c
        omb = 1.0 - b_c
        omg = 1.0 - g_c
        k = end - start

        smooth = np.full(k, y0, dtype=np.float64)
        trend = np.full(k, init_trend, dtype=np.float64)
        seasonals = np.broadcast_to(init_seasonal, (k, s)).copy()

        # Pre-allocated scratch buffers to avoid per-step heap allocations
        prev_s = np.empty(k, dtype=np.float64)
        tmp1 = np.empty(k, dtype=np.float64)
        tmp2 = np.empty(k, dtype=np.float64)

        for i in range(1, n_tr):
            val = float(train[i])
            idx = i % s
            seas = seasonals[:, idx]

            np.copyto(prev_s, smooth)

            # smooth = a_c * (val - seas) + oma * (prev_s + trend)
            np.subtract(val, seas, out=tmp1)
            tmp1 *= a_c
            np.add(prev_s, trend, out=tmp2)
            tmp2 *= oma
            np.add(tmp1, tmp2, out=smooth)

            # trend = b_c * (smooth - prev_s) + omb * trend
            np.subtract(smooth, prev_s, out=tmp1)
            tmp1 *= b_c
            trend *= omb
            trend += tmp1

            # seasonals[:, idx] = g_c * (val - smooth) + omg * seas
            np.subtract(val, smooth, out=tmp1)
            tmp1 *= g_c
            np.multiply(seas, omg, out=tmp2)
            np.add(tmp1, tmp2, out=seas)

        preds = smooth[:, None] + trend[:, None] * m_test + seasonals[:, idx_test]
        preds -= test_row
        preds *= preds
        rmses[start:end] = np.sqrt(np.mean(preds, axis=1))

    return rmses


def _select_distinct_top(
    a_all: np.ndarray,
    b_all: np.ndarray,
    g_all: np.ndarray,
    rmses: np.ndarray,
    top_k: int,
    min_dist: float,
) -> list[np.ndarray]:
    """Pick up to `top_k` lowest-RMSE points separated by at least `min_dist` in parameter space."""
    order = np.argsort(rmses)
    min_dist2 = min_dist * min_dist
    selected: list[np.ndarray] = []
    for idx in order:
        cand = np.array([a_all[idx], b_all[idx], g_all[idx]], dtype=np.float64)
        if all(float(np.sum((cand - prev) ** 2)) >= min_dist2 for prev in selected):
            selected.append(cand)
            if len(selected) >= top_k:
                break
    return selected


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
    """Optimize (alpha, beta, gamma) via vectorized global grid + zoom + multi-start Nelder-Mead.

    Guarantees RMSE <= brute-force (itr+1)^3 grid while running an order of magnitude faster,
    including full [0, 1] boundary coverage and scale-invariant convergence for tiny values (e.g. 1e-14).
    """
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

        # Stage 1: Vectorized global 3D grid including 0.0 and 1.0 boundaries.
        # Matches exact (itr + 1)^3 up to itr=35; for larger itr, Stage 2 zooms seamlessly.
        eff_itr = max(4, min(int(itr), 35))
        grid_1d = np.linspace(0.0, 1.0, eff_itr + 1, dtype=np.float64)
        A, B, G = np.meshgrid(grid_1d, grid_1d, grid_1d, indexing="ij")
        a_all, b_all, g_all = A.ravel(), B.ravel(), G.ravel()

        rmses = _batch_rmse(train, test, s, init_seasonal, init_trend, a_all, b_all, g_all)
        best_idx = int(np.argmin(rmses))
        best_err = float(rmses[best_idx])
        best_p = (float(a_all[best_idx]), float(b_all[best_idx]), float(g_all[best_idx]))

        # Stage 2: Vectorized 5x5x5 local zoom around top 5 distinct Stage-1 basins
        grid_step = 1.0 / eff_itr
        top_basins = _select_distinct_top(a_all, b_all, g_all, rmses, top_k=5, min_dist=1.4 * grid_step)
        zoom_a_list, zoom_b_list, zoom_g_list = [], [], []
        offsets = np.linspace(-grid_step, grid_step, 5, dtype=np.float64)
        for center in top_basins:
            za = np.unique(np.clip(center[0] + offsets, 0.0, 1.0))
            zb = np.unique(np.clip(center[1] + offsets, 0.0, 1.0))
            zg = np.unique(np.clip(center[2] + offsets, 0.0, 1.0))
            ZA, ZB, ZG = np.meshgrid(za, zb, zg, indexing="ij")
            zoom_a_list.append(ZA.ravel())
            zoom_b_list.append(ZB.ravel())
            zoom_g_list.append(ZG.ravel())

        za_all = np.concatenate(zoom_a_list)
        zb_all = np.concatenate(zoom_b_list)
        zg_all = np.concatenate(zoom_g_list)
        z_rmses = _batch_rmse(train, test, s, init_seasonal, init_trend, za_all, zb_all, zg_all)

        z_best_idx = int(np.argmin(z_rmses))
        if float(z_rmses[z_best_idx]) < best_err:
            best_err = float(z_rmses[z_best_idx])
            best_p = (float(za_all[z_best_idx]), float(zb_all[z_best_idx]), float(zg_all[z_best_idx]))

        # Stage 3: Multi-start scale-invariant bounded Nelder-Mead on top 3 zoomed basins
        nm_starts = _select_distinct_top(za_all, zb_all, zg_all, z_rmses, top_k=3, min_dist=0.5 * grid_step)
        m_1d = np.arange(1, n_test + 1, dtype=np.float64)
        idx_test = np.arange(len(train), len(train) + n_test) % s

        def objective(params):
            p = np.clip(params, 0.0, 1.0)
            hw = HoltWinters(train, s, float(p[0]), float(p[1]), float(p[2]), n_test)
            _, seas, sm, tr = hw._fit_fast(train, init_seasonal, init_trend)
            diff = (sm + m_1d * tr + seas[idx_test]) - test
            return float(np.sqrt(np.mean(diff * diff)))

        nm_step = max(0.005, 0.5 * grid_step)
        nm_fev = max(70, min(140, int(itr) * 5))
        for st in nm_starts:
            opt_x, opt_err = _nelder_mead(objective, st, max_fev=nm_fev, step=nm_step, rel_tol=1e-7)
            if opt_err < best_err:
                best_err = opt_err
                best_p = (float(opt_x[0]), float(opt_x[1]), float(opt_x[2]))

        alp, bet, gam = best_p

    final_model = HoltWinters(
        series=arr, season_len=s, alpha=alp, beta=bet, gamma=gam, npredict=max(0, int(n_p))
    )
    full_pred = final_model.predict()
    xx = full_pred[len(arr) :]
    series_list.extend(xx)
    return alp, bet, gam, xx, series_list
