"""Fast LSTM time-series forecaster for Star-Light.

Uses PyTorch (`torch.nn.LSTM`) automatically when installed, and falls back to
a vectorized pure-NumPy LSTM implementation with BPTT + Adam optimization so
forecasting works reliably in every environment without mandatory heavy deps.
"""

from __future__ import annotations

import numpy as np

try:
    import torch
    import torch.nn as nn

    _HAS_TORCH = True
except ImportError:
    _HAS_TORCH = False


def _sigmoid(x: np.ndarray) -> np.ndarray:
    x_clipped = np.clip(x, -30.0, 30.0)
    return 1.0 / (1.0 + np.exp(-x_clipped))


class _NumpyLSTM:
    """Compact, vectorized single-layer LSTM + linear head trained via Adam."""

    def __init__(self, hidden_size: int = 16, seed: int = 42):
        self.hidden_size = int(hidden_size)
        rng = np.random.default_rng(seed)
        h = self.hidden_size
        # Combined gate weights: input [x_t, h_{t-1}] -> [i, f, g, o]
        scale = np.sqrt(2.0 / (1 + h + h))
        self.W = rng.normal(0.0, scale, size=(1 + h, 4 * h))
        self.b = np.zeros(4 * h, dtype=np.float64)
        # Positive forget gate bias helps capture long-range dependencies
        self.b[h : 2 * h] = 1.0

        self.Wy = rng.normal(0.0, np.sqrt(1.0 / h), size=(h, 1))
        self.by = np.zeros(1, dtype=np.float64)

        # Adam state
        self._params = ["W", "b", "Wy", "by"]
        self._m = {k: np.zeros_like(getattr(self, k)) for k in self._params}
        self._v = {k: np.zeros_like(getattr(self, k)) for k in self._params}
        self._t = 0

    def _forward(self, X: np.ndarray):
        """Forward pass for batch X of shape (B, T, 1)."""
        B, T, _ = X.shape
        H = self.hidden_size
        h_prev = np.zeros((B, H), dtype=np.float64)
        c_prev = np.zeros((B, H), dtype=np.float64)

        cache = []
        for t in range(T):
            x_t = X[:, t, :]  # (B, 1)
            z = np.concatenate([x_t, h_prev], axis=1)  # (B, 1 + H)
            gates = z @ self.W + self.b  # (B, 4H)
            i = _sigmoid(gates[:, :H])
            f = _sigmoid(gates[:, H : 2 * H])
            g = np.tanh(gates[:, 2 * H : 3 * H])
            o = _sigmoid(gates[:, 3 * H :])
            c = f * c_prev + i * g
            tanh_c = np.tanh(c)
            h = o * tanh_c
            cache.append((z, i, f, g, o, c_prev, c, tanh_c))
            h_prev, c_prev = h, c

        y_hat = h_prev @ self.Wy + self.by  # (B, 1)
        return y_hat, h_prev, cache

    def _backward_and_step(
        self,
        y_hat: np.ndarray,
        y_true: np.ndarray,
        h_last: np.ndarray,
        cache: list,
        lr: float,
    ) -> float:
        B = y_true.shape[0]
        H = self.hidden_size
        diff = y_hat - y_true  # (B, 1)
        loss = float(np.mean(diff * diff))

        dy = (2.0 / B) * diff  # (B, 1)
        dWy = h_last.T @ dy
        dby = np.sum(dy, axis=0)

        dh = dy @ self.Wy.T  # (B, H)
        dc = np.zeros((B, H), dtype=np.float64)

        dW = np.zeros_like(self.W)
        db = np.zeros_like(self.b)

        for z, i, f, g, o, c_prev, _c, tanh_c in reversed(cache):
            do = dh * tanh_c
            dc_total = dc + dh * o * (1.0 - tanh_c * tanh_c)
            df = dc_total * c_prev
            di = dc_total * g
            dg = dc_total * i

            di_pre = di * i * (1.0 - i)
            df_pre = df * f * (1.0 - f)
            dg_pre = dg * (1.0 - g * g)
            do_pre = do * o * (1.0 - o)

            dgates = np.concatenate([di_pre, df_pre, dg_pre, do_pre], axis=1)
            dW += z.T @ dgates
            db += np.sum(dgates, axis=0)

            dz = dgates @ self.W.T
            dh = dz[:, 1:]
            dc = dc_total * f

        grads = {"W": dW, "b": db, "Wy": dWy, "by": dby}
        self._t += 1
        beta1, beta2, eps = 0.9, 0.999, 1e-8
        for k in self._params:
            g_k = np.clip(grads[k], -5.0, 5.0)
            self._m[k] = beta1 * self._m[k] + (1.0 - beta1) * g_k
            self._v[k] = beta2 * self._v[k] + (1.0 - beta2) * (g_k * g_k)
            m_hat = self._m[k] / (1.0 - beta1**self._t)
            v_hat = self._v[k] / (1.0 - beta2**self._t)
            setattr(self, k, getattr(self, k) - lr * m_hat / (np.sqrt(v_hat) + eps))

        return loss

    def fit(self, X: np.ndarray, y: np.ndarray, epochs: int = 40, lr: float = 0.015, batch_size: int = 64):
        n = X.shape[0]
        if n == 0:
            return
        rng = np.random.default_rng(42)
        bs = min(batch_size, n)
        for _ in range(max(1, int(epochs))):
            perm = rng.permutation(n)
            for start in range(0, n, bs):
                idx = perm[start : start + bs]
                y_hat, h_last, cache = self._forward(X[idx])
                self._backward_and_step(y_hat, y[idx], h_last, cache, lr)

    def predict_one(self, window: np.ndarray) -> float:
        y_hat, _, _ = self._forward(window.reshape(1, -1, 1))
        return float(y_hat[0, 0])


if _HAS_TORCH:

    class _TorchLSTMNet(nn.Module):
        def __init__(self, hidden_size: int = 24, num_layers: int = 1):
            super().__init__()
            self.lstm = nn.LSTM(
                input_size=1,
                hidden_size=hidden_size,
                num_layers=num_layers,
                batch_first=True,
            )
            self.fc = nn.Linear(hidden_size, 1)

        def forward(self, x):
            out, _ = self.lstm(x)
            return self.fc(out[:, -1, :])


class LSTMForecaster:
    """Univariate time-series LSTM forecaster with clean fit/predict API.

    Parameters
    ----------
    seq_len : int
        Lookback window length (number of past steps used to predict the next).
    hidden_size : int
        Number of hidden LSTM units.
    epochs : int
        Training epochs.
    lr : float
        Learning rate for Adam optimizer.
    """

    def __init__(
        self,
        seq_len: int = 12,
        hidden_size: int = 16,
        epochs: int = 35,
        lr: float = 0.015,
        use_torch: bool | None = None,
    ):
        self.seq_len = max(2, int(seq_len))
        self.hidden_size = max(4, int(hidden_size))
        self.epochs = max(1, int(epochs))
        self.lr = float(lr)
        self.use_torch = _HAS_TORCH if use_torch is None else (use_torch and _HAS_TORCH)

        self._min: float = 0.0
        self._scale: float = 1.0
        self._use_log: bool = False
        self._non_negative: bool = False
        self._last_window: np.ndarray | None = None
        self._model = None

    @staticmethod
    def _build_windows(scaled: np.ndarray, seq_len: int) -> tuple[np.ndarray, np.ndarray]:
        n = len(scaled)
        if n <= seq_len:
            raise ValueError(
                f"Time series length ({n}) must be greater than LSTM window ({seq_len})."
            )
        windows = np.lib.stride_tricks.sliding_window_view(scaled, seq_len + 1)
        X = windows[:, :-1, np.newaxis].astype(np.float64, copy=True)
        y = windows[:, -1:].astype(np.float64, copy=True)
        return X, y

    def fit(self, series: np.ndarray) -> "LSTMForecaster":
        arr = np.asarray(series, dtype=np.float64).ravel()
        if arr.size < 4:
            raise ValueError("Time series must contain at least 4 data points for LSTM.")

        # Automatically cap seq_len if series is short
        effective_seq = min(self.seq_len, max(2, arr.size // 3))
        self.seq_len = effective_seq

        # For very long daily series (> 2500 pts), use the most recent 2500 pts for fast training
        train_arr = arr[-2500:] if arr.size > 2500 else arr

        self._non_negative = bool(np.all(train_arr >= 0.0))
        # Use log10 transform for strictly positive multi-decade data (e.g., atmospheric density)
        pos_min = float(np.min(train_arr))
        pos_max = float(np.max(train_arr))
        self._use_log = pos_min > 0.0 and (pos_max / pos_min) > 20.0
        proc_arr = np.log10(train_arr) if self._use_log else train_arr

        self._min = float(np.min(proc_arr))
        max_val = float(np.max(proc_arr))
        span = max_val - self._min
        self._scale = span if span > 1e-12 else 1.0

        scaled = (proc_arr - self._min) / self._scale
        X, y = self._build_windows(scaled, self.seq_len)
        self._last_window = scaled[-self.seq_len :].copy()

        if self.use_torch:
            torch.manual_seed(42)
            model = _TorchLSTMNet(hidden_size=self.hidden_size, num_layers=1)
            optimizer = torch.optim.Adam(model.parameters(), lr=self.lr)
            criterion = nn.MSELoss()

            X_t = torch.from_numpy(X.astype(np.float32))
            y_t = torch.from_numpy(y.astype(np.float32))
            n = X_t.shape[0]
            bs = min(64, n)

            model.train()
            for _ in range(self.epochs):
                perm = torch.randperm(n)
                for start in range(0, n, bs):
                    idx = perm[start : start + bs]
                    optimizer.zero_grad()
                    pred = model(X_t[idx])
                    loss = criterion(pred, y_t[idx])
                    loss.backward()
                    nn.utils.clip_grad_norm_(model.parameters(), 5.0)
                    optimizer.step()
            model.eval()
            self._model = model
        else:
            model = _NumpyLSTM(hidden_size=self.hidden_size, seed=42)
            model.fit(X, y, epochs=self.epochs, lr=self.lr, batch_size=64)
            self._model = model

        return self

    def predict(self, steps: int) -> np.ndarray:
        if self._model is None or self._last_window is None:
            raise RuntimeError("LSTMForecaster must be fitted before calling predict().")

        steps = int(steps)
        if steps <= 0:
            return np.array([], dtype=np.float64)

        window = self._last_window.copy()
        preds_scaled = np.empty(steps, dtype=np.float64)

        if self.use_torch:
            with torch.no_grad():
                for i in range(steps):
                    inp = torch.from_numpy(window.reshape(1, -1, 1).astype(np.float32))
                    nxt = float(self._model(inp).item())
                    nxt = float(np.clip(nxt, -0.1, 1.1))
                    preds_scaled[i] = nxt
                    window = np.roll(window, -1)
                    window[-1] = nxt
        else:
            for i in range(steps):
                nxt = self._model.predict_one(window)
                nxt = float(np.clip(nxt, -0.1, 1.1))
                preds_scaled[i] = nxt
                window = np.roll(window, -1)
                window[-1] = nxt

        restored = preds_scaled * self._scale + self._min
        if self._use_log:
            restored = np.power(10.0, restored)
        elif self._non_negative:
            restored = np.maximum(0.0, restored)
        return restored
