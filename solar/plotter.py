"""Solar activity plotting module using PyQtGraph."""

from __future__ import annotations

from methods.plot import Plot
from solar.predict import SolarPrediction


class SolarPlot(SolarPrediction):
    """Plot Solar Activity (SSN, F10.7, Irradiance, CME) using PyQtGraph."""

    def __init__(self, yy, mm, dd, timeline="monthly", out="widget", dark=False):
        super().__init__(yy, mm, dd, timeline)
        self.dark = dark
        self.out = out
        assert self.out in ("widget", "instant", "png"), "out must be one of ['widget', 'instant', 'png']"

    def plot(self, activity, season=None, itr=None, arima=None, sarima=None, lstm=None, cme_prop="Central PA"):
        if season is not None:
            predict = self.smooth_Prediction(season, itr, activity, cme_prop=cme_prop)
            _name = f"{self.timeline}_{self.yy}_{self.mm}_{self.dd}_{activity}_{itr}_TSE"
        elif arima is not None:
            predict = self.arima_Prediction(arima[0], arima[1], arima[2], activity, cme_prop=cme_prop)
            _name = f"{self.timeline}_{self.yy}_{self.mm}_{self.dd}_{activity}_{arima}_ARIMA"
        elif sarima is not None:
            predict = self.sarima_Prediction(
                sarima[0], sarima[1], sarima[2], sarima[3], sarima[4], sarima[5], sarima[6],
                activity, cme_prop=cme_prop,
            )
            _name = f"{self.timeline}_{self.yy}_{self.mm}_{self.dd}_{activity}_{sarima}_SARIMA"
        elif lstm is not None:
            predict = self.lstm_Prediction(lstm[0], lstm[1], lstm[2], activity, cme_prop=cme_prop)
            _name = f"{self.timeline}_{self.yy}_{self.mm}_{self.dd}_{activity}_{lstm}_LSTM"
        else:
            raise ValueError("Specify one of season/itr, arima, sarima, or lstm parameters.")

        x = [predict["date"], predict["data"]]
        y = [predict["f_date"], predict["f_data"]]
        forecast_arg = y if len(y[0]) > 0 else None

        label = f"CME ({cme_prop})" if activity == "CME" else activity
        graph = Plot.line(
            x,
            forecast_arg,
            out=self.out,
            dark=self.dark,
            title=f"{label} ({self.timeline.capitalize()}) Forecast",
            x_lable="Date",
            y_lable=label,
            name=_name,
        )
        return graph, x, y

    def load_plot(self, xx_, yy_=None, xx="SSN", name="solar_plot"):
        assert isinstance(xx_, list), "Input series must be a [dates, values] list."
        forecast_arg = yy_ if (isinstance(yy_, list) and len(yy_) >= 2 and len(yy_[0]) > 0) else None
        return Plot.line(
            xx_,
            forecast_arg,
            out=self.out,
            dark=self.dark,
            title=f"{xx} ({self.timeline.capitalize()}) Plot",
            x_lable="Date",
            y_lable=xx,
            name=name or "solar_plot",
        )
