"""Solar activity prediction using T.S.E, ARIMA, SARIMA, and LSTM."""

from __future__ import annotations

from math import cos, pi
from numpy import array

from methods.arima import ARIMA
from methods.load import Data, Date
from methods.lstm import LSTMForecaster
from methods.sarima import SARIMA
from methods.smoothing import parameters


class SolarPrediction:
    """Predict Solar Activity (SSN, F10.7, Irradiance, CME) using T.S.E, ARIMA, SARIMA, or LSTM."""

    ACTIVITY_COL = {"SSN": 1, "F10.7": 2, "Irradiance": 3}
    CME_COL = {"Central PA": 1, "Linear Speed": 2, "MPA": 3, "20R Speed": 4, "Width": 5}

    def __init__(self, yy, mm, dd, timeline="daily"):
        self.timeline = timeline
        self.report = "Empty"
        self.energy = "Empty"
        self.yy = int(yy)
        self.mm = int(mm)
        self.dd = int(dd)

        assert 1996 <= self.yy <= 2035, "Year must be in range [1996, 2035]"
        assert 1 <= self.mm <= 12, "Month must be in range [1, 12]"
        assert 1 <= self.dd <= 31, "Day must be in range [1, 31]"

        csvfile = "data/SILCO_Pd.csv" if self.timeline == "daily" else "data/SILCO_Pm.csv"
        data = Data(csvfile)
        search_day = self.dd if self.timeline == "daily" else 1
        gofi = data.find(self.yy, self.mm, search_day, 3)

        self.x = [[], [], [], []]
        self.y = [[], []]
        self.forecast = False
        if gofi is False:
            self.forecast = True
            gofi = data.multi_sort(3)

        self.x[0] = list(gofi["date"])
        self.x[1] = list(gofi["data1"])
        self.x[2] = list(gofi["data2"])
        self.x[3] = list(gofi["data3"])

    @staticmethod
    def julian(year: int, month: int, day: int) -> float:
        if month < 2:
            year -= 1
            month += 12
        if year > 1582 or (month <= 10 and day > 15):
            a = int(year / 100)
            b = 2 - a + int(a / 4)
        else:
            b = 0
        c = int((365.25 * year) - 0.75) if year < 0 else int(365.25 * year)
        d = int(30.6001 * (month + 1))
        return b + c + d + day + 1720994.5

    def _forecast_window(self, activity: str):
        if activity == "CME":
            return self._load_cme_series()

        col_idx = self.ACTIVITY_COL[activity]
        dates = list(self.x[0])
        values = list(self.x[col_idx])

        rr = (
            int(self.julian(1996, 1, 1) - self.julian(1954, 4, 1)) + 2
            if self.timeline == "daily"
            else (1965 - 1954) * 12 - 1
        )
        ff = (
            int(self.julian(self.yy, self.mm, self.dd) - self.julian(1996, 1, 1))
            if self.timeline == "daily"
            else (self.yy - 1965) * 12 + self.mm - 1
        )
        dset = values[rr:]
        steps = max(0, ff - len(dset) - 1) if self.forecast else 0
        return dates, values, dset, steps

    def _load_cme_series(self, cme_prop="Central PA"):
        col_idx = self.CME_COL.get(cme_prop, 1)
        data = Data("data/CMEs_av24.csv").multi_sort(5)
        dates = list(data["date"])
        values = list(data[f"data{col_idx}"])
        last_dt = dates[-1]
        if self.timeline == "daily":
            steps = max(0, int(self.julian(self.yy, self.mm, self.dd) - self.julian(last_dt.year, last_dt.month, last_dt.day)))
        else:
            steps = max(0, (self.yy - last_dt.year) * 12 + (self.mm - last_dt.month))
        return dates, values, values, steps

    def _append_future(self, dates, values, pred):
        f_vals = list(pred)
        values.extend(f_vals)
        f_dates = (
            Date(dates[-1]).daily(len(f_vals))
            if self.timeline == "daily"
            else Date(dates[-1]).monthly(len(f_vals))
        )
        dates.extend(f_dates)
        return dates, values, f_dates, f_vals

    def _build_result(self, method_label, activity, dates, values, f_dates, f_vals, phi):
        observation = values[-1]
        maximum = max(values)
        maximum_date = dates[values.index(maximum)]
        report = self.information(method_label, activity, observation, maximum, maximum_date, phi)
        return {
            "observation": observation,
            "date": dates,
            "data": values,
            "f_date": f_dates,
            "f_data": f_vals,
            "max": maximum,
            "max_d": maximum_date,
            "report": report,
        }

    def smooth_Prediction(self, season=144, itr=10, activity="SSN", phi=0, cme_prop="Central PA"):
        if self.timeline == "daily":
            season = 4490
        if activity == "CME":
            dates, values, dset, steps = self._load_cme_series(cme_prop)
            season = min(season, max(2, len(dset) // 3))
        else:
            dates, values, dset, steps = self._forecast_window(activity)

        f_dates, f_vals = [], []
        if steps > 0:
            a = parameters(list(dset), season, int(itr), steps)
            dates, values, f_dates, f_vals = self._append_future(dates, values, a[3])

        return self._build_result("H.W Triple Smooth", activity, dates, values, f_dates, f_vals, phi)

    def arima_Prediction(self, p, d, q, activity="SSN", phi=0, cme_prop="Central PA"):
        if activity == "CME":
            dates, values, dset, steps = self._load_cme_series(cme_prop)
        else:
            dates, values, dset, steps = self._forecast_window(activity)

        f_dates, f_vals = [], []
        if steps > 0:
            model = ARIMA(p, d, q)
            model.fit(array(dset))
            pred = model.predict(array(dset), steps).tolist()
            dates, values, f_dates, f_vals = self._append_future(dates, values, pred)

        return self._build_result(f"ARIMA({p},{d},{q})", activity, dates, values, f_dates, f_vals, phi)

    def sarima_Prediction(self, p, d, q, P, D, Q, s, activity="SSN", phi=0, cme_prop="Central PA"):
        if activity == "CME":
            dates, values, dset, steps = self._load_cme_series(cme_prop)
        else:
            dates, values, dset, steps = self._forecast_window(activity)

        f_dates, f_vals = [], []
        if steps > 0:
            model = SARIMA((p, d, q), (P, D, Q, s))
            model.fit(array(dset))
            pred = model.predict(steps).tolist()
            dates, values, f_dates, f_vals = self._append_future(dates, values, pred)

        return self._build_result(
            f"SARIMA({p},{d},{q})({P},{D},{Q},{s})", activity, dates, values, f_dates, f_vals, phi
        )

    def lstm_Prediction(self, seq_len=12, hidden_size=16, epochs=35, activity="SSN", phi=0, cme_prop="Central PA"):
        if activity == "CME":
            dates, values, dset, steps = self._load_cme_series(cme_prop)
        else:
            dates, values, dset, steps = self._forecast_window(activity)

        f_dates, f_vals = [], []
        if steps > 0:
            model = LSTMForecaster(seq_len=seq_len, hidden_size=hidden_size, epochs=epochs)
            model.fit(array(dset))
            pred = model.predict(steps).tolist()
            dates, values, f_dates, f_vals = self._append_future(dates, values, pred)

        return self._build_result(
            f"LSTM(win={seq_len}, h={hidden_size}, ep={epochs})",
            activity,
            dates,
            values,
            f_dates,
            f_vals,
            phi,
        )

    def deep_Prediction(self, seq_len=12, hidden_size=16, epochs=35, activity="SSN", phi=0, cme_prop="Central PA"):
        return self.lstm_Prediction(seq_len, hidden_size, epochs, activity=activity, phi=phi, cme_prop=cme_prop)

    def information(self, forecast, activity, observation, maximum, maximum_date, phi):
        if activity == "Irradiance":
            angle = float(phi)
            counter = 0
            while angle > 90:
                angle = abs(angle - 90)
                counter += 1
            if counter % 2 == 0 and angle != 0:
                direction = "Direct Orbit"
            elif angle == 0:
                direction = "Equatorial Orbit"
            else:
                direction = "Retrograde Orbit"
            min_irr = observation * cos(float(phi) * (pi / 180.0))
            self.report = (
                f"Total Solar Irradiance = {observation} W/m^2 \n"
                f"Maximum Solar Irradiance at latitude 0 degree = {observation} W/m^2 \n"
                f"Minimum Solar Irradiance at latitude {phi} degree = {min_irr} W/m^2 \n"
                f"Orbit Type = {direction} \n"
                f"The Maximum Irradiance is = {maximum} W/m^2 \n"
                f"Occurrence in {maximum_date} \n"
                f"The prediction is done using {forecast} Algorithm"
            )
            self.energy = f"i0 -> {observation} W/m^2,  i{phi} -> {min_irr} W/m^2"
        elif activity == "SSN":
            self.report = (
                f"Total Sun Spot Number = {observation} Spot \n"
                f"The Maximum SSN is = {maximum} spot \n"
                f"Occurrence in {maximum_date} \n"
                f"The prediction is done using {forecast} Algorithm"
            )
        elif activity == "F10.7":
            self.report = (
                f"Total Emission of Solar Radio Flux 10.7 cm = {observation} sfu [10^-22 W.m^-2 Hz^-1] \n"
                f"The Maximum F10.7 is = {maximum} sfu \n"
                f"Occurrence in {maximum_date} \n"
                f"The prediction is done using {forecast} Algorithm"
            )
        else:
            self.report = (
                f"Solar {activity} Observation = {observation} \n"
                f"Maximum {activity} = {maximum} \n"
                f"Occurrence in {maximum_date} \n"
                f"The prediction is done using {forecast} Algorithm"
            )
        return self.report
