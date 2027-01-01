"""Atmosphere plotting module using PyQtGraph."""

from __future__ import annotations

from atmosphere.predict import AtmospherePrediction
from methods.plot import Plot


class AtmospherePlot(AtmospherePrediction):
    """Plot atmospheric property observations and forecasts using PyQtGraph."""

    def __init__(self, height, yy, mm, xx, lat=0.0, lng=0.0, out="widget", dark=False):
        super().__init__(height, yy, mm, xx, lat, lng)
        self.dark = dark
        self.out = out
        assert self.out in ("widget", "instant", "png"), "out must be one of ['widget', 'instant', 'png']"

    def plot(self, season=None, itr=None, arima=None, sarima=None, lstm=None):
        if season is not None:
            predict = self.smooth_Prediction(season, itr)
            _name = f"{self.height}_{self.yy}_{self.mm}_{self.xx}_{self.lat}_{self.lng}_{itr}_TSE"
        elif arima is not None:
            predict = self.arima_Prediction(arima[0], arima[1], arima[2])
            _name = f"{self.height}_{self.yy}_{self.mm}_{self.xx}_{self.lat}_{self.lng}_{arima}_ARIMA"
        elif sarima is not None:
            predict = self.sarima_Prediction(
                sarima[0], sarima[1], sarima[2], sarima[3], sarima[4], sarima[5], sarima[6]
            )
            _name = f"{self.height}_{self.yy}_{self.mm}_{self.xx}_{self.lat}_{self.lng}_{sarima}_SARIMA"
        elif lstm is not None:
            predict = self.lstm_Prediction(lstm[0], lstm[1], lstm[2])
            _name = f"{self.height}_{self.yy}_{self.mm}_{self.xx}_{self.lat}_{self.lng}_{lstm}_LSTM"
        else:
            raise ValueError("Specify one of season/itr, arima, sarima, or lstm parameters.")

        x = [predict["date"], predict["data"]]
        y = [predict["f_date"], predict["f_data"]]
        forecast_arg = y if len(y[0]) > 0 else None

        graph = Plot.line(
            x,
            forecast_arg,
            out=self.out,
            dark=self.dark,
            title=f"{self.height:g} km {self.xx} Forecast",
            x_lable="Date",
            y_lable=f"{self.xx} {self.units[self.xx]}",
            name=_name,
        )
        return graph, x, y

    def load_plot(self, xx_, yy_=None, name="atmosphere_plot"):
        assert isinstance(xx_, list), "Input series must be a [dates, values] list."
        forecast_arg = yy_ if (isinstance(yy_, list) and len(yy_) >= 2 and len(yy_[0]) > 0) else None
        return Plot.line(
            xx_,
            forecast_arg,
            out=self.out,
            dark=self.dark,
            title=f"{self.height:g} km {self.xx} Plot",
            x_lable="Date",
            y_lable=f"{self.xx} {self.units[self.xx]}",
            name=name or "atmosphere_plot",
        )
