"""Manual CSV time-series forecasting using T.S.E, ARIMA, SARIMA, and LSTM."""

from __future__ import annotations

from numpy import array

from methods.arima import ARIMA
from methods.load import Data, Date
from methods.lstm import LSTMForecaster
from methods.sarima import SARIMA
from methods.smoothing import parameters


class Prediction:
    """Forecast a column of a user-supplied CSV time series."""

    def __init__(self, data, columns, steps):
        self.steps = int(steps)
        self.data = data
        self.columns = int(columns)

    def _load(self):
        col_idx = max(1, self.columns - 1)
        loaded = Data(self.data).multi_sort(col_idx)
        return list(loaded["date"]), list(loaded[f"data{col_idx}"])

    @staticmethod
    def _finish(x_dates, x_vals, f_vals):
        f_dates = Date(x_dates[-1]).monthly(len(f_vals))
        x_dates.extend(f_dates)
        observation = f_vals[-1] if f_vals else x_vals[-1]
        maximum = max(x_vals)
        maximum_date = x_dates[x_vals.index(maximum)]
        return {
            "observation": observation,
            "date": x_dates,
            "data": x_vals,
            "f_date": f_dates,
            "f_data": f_vals,
            "max": maximum,
            "max_d": maximum_date,
        }

    def smooth_Prediction(self, season, itr):
        x_dates, x_vals = self._load()
        a = parameters(x_vals, season, int(itr), self.steps)
        return self._finish(x_dates, a[4], a[3])

    def arima_Prediction(self, p, d, q):
        x_dates, x_vals = self._load()
        model = ARIMA(p, d, q)
        model.fit(array(x_vals))
        pred = model.predict(array(x_vals), self.steps).tolist()
        x_vals.extend(pred)
        return self._finish(x_dates, x_vals, pred)

    def sarima_Prediction(self, p, d, q, P, D, Q, s):
        x_dates, x_vals = self._load()
        model = SARIMA((p, d, q), (P, D, Q, s))
        model.fit(array(x_vals))
        pred = model.predict(self.steps).tolist()
        x_vals.extend(pred)
        return self._finish(x_dates, x_vals, pred)

    def lstm_Prediction(self, seq_len=12, hidden_size=16, epochs=35):
        x_dates, x_vals = self._load()
        model = LSTMForecaster(seq_len=seq_len, hidden_size=hidden_size, epochs=epochs)
        model.fit(array(x_vals))
        pred = model.predict(self.steps).tolist()
        x_vals.extend(pred)
        return self._finish(x_dates, x_vals, pred)
