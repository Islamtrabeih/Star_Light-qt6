"""Fast vectorized SARIMA implementation."""

from __future__ import annotations

import numpy as np


class SARIMA:
    def __init__(self, order: tuple, seasonal_order: tuple):
        """
        Vectorized SARIMA implementation with seasonal and non-seasonal differencing.
        :param order: (p, d, q)
        :param seasonal_order: (P, D, Q, s)
        """
        self.p, self.d, self.q = (int(v) for v in order)
        self.P, self.D, self.Q, self.s = (int(v) for v in seasonal_order)
        self.coef_ = None
        self.original = None
        self.fitted = None

    @staticmethod
    def _difference(x: np.ndarray, lag: int, d: int) -> np.ndarray:
        out = x
        for _ in range(d):
            out = out[lag:] - out[:-lag]
        return out

    @staticmethod
    def _undo_difference(diff_x: np.ndarray, initial: np.ndarray, lag: int, d: int) -> np.ndarray:
        if d == 0:
            return diff_x
        out = diff_x
        for _ in range(d):
            res = np.empty(len(initial) + len(out), dtype=np.float64)
            res[:lag] = initial[-lag:]
            for idx in range(len(out)):
                res[lag + idx] = out[idx] + res[idx]
            out = res[lag:]
        return out

    def fit(self, x: np.ndarray) -> "SARIMA":
        arr = np.asarray(x, dtype=np.float64).ravel()
        self.original = arr.copy()

        x_diff = self._difference(arr, lag=1, d=self.d)
        if self.D > 0 and self.s > 0:
            x_diff = self._difference(x_diff, lag=self.s, d=self.D)

        max_lag = max(self.p, self.s * self.P)
        if len(x_diff) <= max_lag:
            raise ValueError(
                f"Differenced series too short ({len(x_diff)}) for max lag ({max_lag})."
            )

        n_samples = len(x_diff) - max_lag
        idx = np.arange(max_lag, len(x_diff))
        cols = [np.ones(n_samples, dtype=np.float64)]
        for lag in range(1, self.p + 1):
            cols.append(x_diff[idx - lag])
        for lag in range(1, self.P + 1):
            cols.append(x_diff[idx - self.s * lag])

        X = np.column_stack(cols)
        y = x_diff[idx]

        self.coef_ = np.linalg.lstsq(X, y, rcond=None)[0]
        fitted_diff = X @ self.coef_
        self.fitted = self._reconstruct(fitted_diff)
        return self

    def _reconstruct(self, fitted_diff: np.ndarray) -> np.ndarray:
        aligned = np.full_like(self.original, np.nan, dtype=np.float64)
        start_idx = self.d + self.s * self.D + max(self.p, self.s * self.P)
        if start_idx >= len(self.original):
            return aligned

        recon = fitted_diff
        if self.D > 0 and self.s > 0:
            seasonal_init = self.original[self.d : self.d + self.s * self.D]
            recon = self._undo_difference(recon, initial=seasonal_init, lag=self.s, d=self.D)
        if self.d > 0:
            recon = self._undo_difference(recon, initial=self.original[: self.d], lag=1, d=self.d)

        length = min(len(aligned) - start_idx, len(recon))
        aligned[start_idx : start_idx + length] = recon[:length]
        return aligned

    def predict(self, steps: int) -> np.ndarray:
        steps = int(steps)
        if steps <= 0:
            return np.array([], dtype=np.float64)

        # Keep rolling buffers at each differencing level so forecasting is O(steps) instead of O(steps * N)
        ns_buffers = []
        curr = self.original.copy()
        for _ in range(self.d):
            ns_buffers.append(float(curr[-1]))
            curr = curr[1:] - curr[:-1]

        s_buffers = []
        for _ in range(self.D):
            s_buffers.append(list(curr[-self.s :]))
            curr = curr[self.s :] - curr[: -self.s]

        diff_history = list(curr)
        forecasts = np.empty(steps, dtype=np.float64)

        for step in range(steps):
            feats = [1.0]
            for lag in range(1, self.p + 1):
                feats.append(diff_history[-lag])
            for lag in range(1, self.P + 1):
                feats.append(diff_history[-self.s * lag])

            pred_diff = float(np.dot(feats, self.coef_))
            diff_history.append(pred_diff)

            # Undo seasonal differencing
            val = pred_diff
            for lvl in range(self.D - 1, -1, -1):
                buf = s_buffers[lvl]
                val = val + buf[-self.s]
                buf.append(val)

            # Undo non-seasonal differencing
            for lvl in range(self.d - 1, -1, -1):
                val = val + ns_buffers[lvl]
                ns_buffers[lvl] = val

            forecasts[step] = val

        return forecasts
