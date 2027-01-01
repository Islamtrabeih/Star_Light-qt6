"""Atmospheric property prediction using T.S.E, ARIMA, SARIMA, and LSTM."""

from __future__ import annotations

from numpy import array

from atmosphere.composition import composition
from methods.arima import ARIMA
from methods.load import Date
from methods.lstm import LSTMForecaster
from methods.sarima import SARIMA
from methods.smoothing import parameters


class AtmospherePrediction:
    """Predict Earth atmospheric properties using T.S.E, ARIMA, SARIMA, or LSTM."""

    UNITS = {
        "Density": "(g/cm³)",
        "Temperature": "(K)",
        "Atomic Oxygen": "(atom/cm³)",
        "Oxygen": "(particle/cm³)",
        "Atomic Nitrogen": "(atom/cm³)",
        "Nitrogen": "(particle/cm³)",
        "Helium": "(atom/cm³)",
        "Hydrogen": "(atom/cm³)",
        "Argon": "(atom/cm³)",
    }

    PROP_MAP = {
        "Helium": (0, 0),
        "Atomic Oxygen": (0, 1),
        "Atomic Nitrogen": (0, 2),
        "Oxygen": (0, 3),
        "Argon": (0, 4),
        "Density": (0, 5),
        "Hydrogen": (0, 6),
        "Nitrogen": (0, 7),
        "Temperature": (1, 1),
    }

    def __init__(self, height, yy, mm, xx, lat=0.0, lng=0.0, lst_hour=12.0):
        self.height = float(height)
        self.yy = int(yy)
        self.mm = int(mm)
        self.xx = xx
        self.lat = float(lat)
        self.lng = float(lng)
        self.lst_hour = float(lst_hour)
        self.units = self.UNITS
        self.prop = self.PROP_MAP

        assert self.xx in self.prop, (
            'The property does not exist; it must be one of '
            '["Argon", "Density", "Temperature", "Atomic Oxygen", "Oxygen", '
            '"Atomic Nitrogen", "Nitrogen", "Helium", "Hydrogen"]'
        )
        assert 100 <= self.height <= 1000, "Height must be in range [100, 1000] km"
        assert 1996 <= self.yy <= 2035, "Year must be in range [1996, 2035]"
        assert 1 <= self.mm <= 12, "Month must be in range [1, 12]"

    def _load_series(self):
        eler, elec = self.prop[self.xx]
        dates, values = composition(
            self.height, eler, elec, [self.yy, self.mm], self.lat, self.lng, lst_hour=self.lst_hour
        )
        target_rows = (self.yy - 1965) * 12 + self.mm
        return dates, values, target_rows

    def _format_output(self, dates, values, f_dates, f_values, report=None, method_name=""):
        observation = values[-1]
        maximum = max(values)
        maximum_date = dates[values.index(maximum)]
        unit = self.units[self.xx]

        report_text = report
        if report == "long":
            report_text = (
                f"The {self.xx} at {self.yy}-{self.mm:02d} => {observation} {unit}\n"
                f"Method => {method_name}\n"
                f"The Maximum {self.xx} => {maximum} {unit}\n"
                f"Occurrence in {maximum_date}\n"
                f"The Data per Month from 1965 => {values}\n\n"
            )
        elif report == "short":
            report_text = (
                f"The {self.xx} at {self.yy}-{self.mm:02d} => {observation} {unit}\n"
                f"Method => {method_name}\n"
                f"The Maximum {self.xx} => {maximum} {unit}\n"
                f"Occurrence in {maximum_date}\n\n"
            )

        return {
            "observation": observation,
            "date": dates,
            "data": values,
            "f_date": f_dates,
            "f_data": f_values,
            "max": maximum,
            "max_d": maximum_date,
            "report": report_text,
        }

    def smooth_Prediction(self, season, itr, report=None):
        dates, values, rr = self._load_series()
        x_dates, x_vals = list(dates), list(values)
        f_dates, f_vals = [], []

        if rr <= len(x_vals):
            x_dates, x_vals = x_dates[:rr], x_vals[:rr]
        else:
            steps = rr - len(x_vals)
            a = parameters(x_vals, season, int(itr), steps)
            x_vals, f_vals = a[4], a[3]
            future = Date(x_dates[-1]).monthly(len(f_vals))
            x_dates.extend(future)
            f_dates.extend(future)

        return self._format_output(x_dates, x_vals, f_dates, f_vals, report, "Holt-Winters T.S.E")

    def arima_Prediction(self, p, d, q, report=None):
        dates, values, rr = self._load_series()
        x_dates, x_vals = list(dates), list(values)
        f_dates, f_vals = [], []

        if rr <= len(x_vals):
            x_dates, x_vals = x_dates[:rr], x_vals[:rr]
        else:
            steps = rr - len(x_vals)
            model = ARIMA(p, d, q)
            model.fit(array(x_vals))
            pred = model.predict(array(x_vals), steps).tolist()
            x_vals.extend(pred)
            f_vals.extend(pred)
            future = Date(x_dates[-1]).monthly(len(f_vals))
            x_dates.extend(future)
            f_dates.extend(future)

        return self._format_output(x_dates, x_vals, f_dates, f_vals, report, f"ARIMA({p},{d},{q})")

    def sarima_Prediction(self, p, d, q, P, D, Q, s, report=None):
        dates, values, rr = self._load_series()
        x_dates, x_vals = list(dates), list(values)
        f_dates, f_vals = [], []

        if rr <= len(x_vals):
            x_dates, x_vals = x_dates[:rr], x_vals[:rr]
        else:
            steps = rr - len(x_vals)
            model = SARIMA((p, d, q), (P, D, Q, s))
            model.fit(array(x_vals))
            pred = model.predict(steps).tolist()
            x_vals.extend(pred)
            f_vals.extend(pred)
            future = Date(x_dates[-1]).monthly(len(f_vals))
            x_dates.extend(future)
            f_dates.extend(future)

        return self._format_output(
            x_dates, x_vals, f_dates, f_vals, report, f"SARIMA({p},{d},{q})({P},{D},{Q},{s})"
        )

    def lstm_Prediction(self, seq_len=12, hidden_size=16, epochs=35, report=None):
        dates, values, rr = self._load_series()
        x_dates, x_vals = list(dates), list(values)
        f_dates, f_vals = [], []

        if rr <= len(x_vals):
            x_dates, x_vals = x_dates[:rr], x_vals[:rr]
        else:
            steps = rr - len(x_vals)
            model = LSTMForecaster(seq_len=seq_len, hidden_size=hidden_size, epochs=epochs)
            model.fit(array(x_vals))
            pred = model.predict(steps).tolist()
            x_vals.extend(pred)
            f_vals.extend(pred)
            future = Date(x_dates[-1]).monthly(len(f_vals))
            x_dates.extend(future)
            f_dates.extend(future)

        return self._format_output(
            x_dates, x_vals, f_dates, f_vals, report, f"LSTM(win={seq_len}, h={hidden_size}, ep={epochs})"
        )

    def deep_Prediction(self, seq_len=12, hidden_size=16, epochs=35, report=None):
        """Alias for LSTM deep-learning prediction."""
        return self.lstm_Prediction(seq_len=seq_len, hidden_size=hidden_size, epochs=epochs, report=report)
