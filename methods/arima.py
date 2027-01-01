"""Fast vectorized ARIMA implementation."""

from __future__ import annotations

import numpy as np


class ARIMA:
    def __init__(self, p: int, d: int, q: int):
        self.p = max(1, int(p))
        self.d = max(0, int(d))
        self.q = max(0, int(q))
        self.coef_ = None
        self.resid = None
        self.original_data = None
        self.diff_data = None
        self.fitted_values = None

    @staticmethod
    def difference(x: np.ndarray, lag: int = 1) -> np.ndarray:
        return x[lag:] - x[:-lag]

    @staticmethod
    def undo_difference(x: np.ndarray, initial: float, lag: int = 1) -> np.ndarray:
        return np.r_[initial, x].cumsum()[1:]

    @staticmethod
    def _lag_view(x: np.ndarray, lag: int) -> tuple[np.ndarray, np.ndarray]:
        if len(x) <= lag:
            raise ValueError(f"Series length ({len(x)}) must exceed AR lag p ({lag}).")
        windows = np.lib.stride_tricks.sliding_window_view(x, lag + 1)
        return windows[:, :-1].copy(), windows[:, -1].copy()

    def fit(self, x: np.ndarray) -> "ARIMA":
        arr = np.asarray(x, dtype=np.float64).ravel()
        self.original_data = arr.copy()

        diff_x = self._apply_differencing(arr)
        self.diff_data = diff_x

        X, y = self._lag_view(diff_x, self.p)
        X_design = np.hstack([np.ones((X.shape[0], 1), dtype=np.float64), X])

        # Use numerically stable least-squares instead of explicit matrix inversion
        self.coef_ = np.linalg.lstsq(X_design, y, rcond=None)[0]
        diff_fitted = X_design @ self.coef_
        self.resid = y - diff_fitted
        self.fitted_values = self._reconstruct_original(diff_fitted)
        return self

    def _reconstruct_original(self, diff_fitted: np.ndarray) -> np.ndarray:
        if self.d == 0:
            return diff_fitted

        start_idx = self.p + self.d
        reconstructed = diff_fitted.copy()
        for level in range(self.d - 1, -1, -1):
            base = self.original_data
            for _ in range(level):
                base = self.difference(base)
            initial_value = base[self.p + (self.d - 1 - level)]
            reconstructed = self.undo_difference(reconstructed, initial=initial_value, lag=1)

        full_fitted = np.full_like(self.original_data, np.nan, dtype=np.float64)
        full_fitted[start_idx : start_idx + len(reconstructed)] = reconstructed[: len(full_fitted) - start_idx]
        return full_fitted

    def predict(self, x: np.ndarray, steps: int = 1) -> np.ndarray:
        steps = int(steps)
        if steps <= 0:
            return np.array([], dtype=np.float64)

        orig = np.asarray(x, dtype=np.float64).ravel()
        # Save last values at each differencing level for exact undifferencing
        last_levels = []
        curr = orig.copy()
        for _ in range(self.d):
            last_levels.append(float(curr[-1]))
            curr = self.difference(curr)

        history = list(curr[-self.p :])
        preds = np.empty(steps, dtype=np.float64)
        coef_0 = float(self.coef_[0])
        coef_ar = self.coef_[1:]

        for i in range(steps):
            y_hat = coef_0 + float(np.dot(history[-self.p :], coef_ar))
            preds[i] = y_hat
            history.append(y_hat)

        # Invert differencing from innermost level back to original scale
        reconstructed = preds
        for last_val in reversed(last_levels):
            reconstructed = np.cumsum(reconstructed) + last_val

        return reconstructed

    def _apply_differencing(self, x: np.ndarray) -> np.ndarray:
        diff = x.copy()
        for _ in range(self.d):
            diff = self.difference(diff)
        return diff
