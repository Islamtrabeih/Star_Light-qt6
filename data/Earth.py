#https://nssdc.gsfc.nasa.gov/planetary/factsheet/earthfact.html


class Earth():
    def bulck(self):
        x = {"mass": 5.9722 * 10 ** 24, "mass.unit":"kg", "volume": 108.321 * 10 ** 10, "volume.unit": "km^3","equatorial_R": 6378.137,
             "equatorial_R.unit": "km", "polar_R": 6356.752, "polar_R.unit": "km", "volumetric mean_R": 6371.000, "volumetric mean_R.unit": "km",
             "Core_R": 3485, "Core_R.unit": "km", "ellipticity": 0.003353, "Mean density": 5513, "Mean density.unit": "kg/m^3",
             "surface_G": 9.798,"surface_G.unit": "m/s^2", "surface acceleration": 9.780, "surface acceleration.unit": "m/s^2",
             "escape velocity": 11.186, "Escape velocity.unit": "km/s", "gravitional_P": 0.39860 * 10 ** 6, "gravitional_P.unit": "km^3/s^2",
             "bond albedo": 0.306, "geometric albedo": 0.434, "v_band magnitude": -3.99, "solar irradiance": 1361.0, "solar irradiance.unit": "W/m^2",
             "black_body temperature": 254.0, "black_body temperature.unit": "K", "topographic range": 20.4, "topographic range.unit": "km",
             "moment of inertia": 0.3308, "moment of inertia.unit": "I/MR^2", "J2": 1082.63 * 10 ** -6, "number of natural satellites": 1,
             "planetary ring system": False}
        return x[self]


    def orbital(self):
        x = {"semimajor_axis": 149.598 * 10 ** 6, "semimajor_axis.unit": "km", "sidereal orbit period": 365.256, "sidereal orbit period.unit": "days",
             "tropical orbit period": 365.242, "tropical orbit period.unit": "days",  "perihelion": 147.095 * 10 ** 6, "perihelion.unit": "km",
             "aphelion": 152.100 * 10 **6, "aphelion.unit": "km", "mean_orbital velocity": 29.78, "mean_orbital velocity.unit": "km/s",
             "max_orbital velocity": 30.29, "max_orbital velocity.unit": "km/s", "min_orbital velocity":29.29, "min_orbital velocity.unit": "km/s",
             "orbit inclination": 0.000, "orbit inclination.unit": "deg", "inclination of equator": 23.44, "inclination of equator.unit": "deg",
             "orbit eccentricity": 0.0167, "sidereal rotation period": 23.9345, "sidereal rotation period.unit": "hrs", "length of day": 24.0000,
             "length of day.unit": "hrs"}
        return x[self]


    def mean_orbital(self):
        x ={"semimajor_axis": 1.00000011, "semimajor_axis.unit": "AU", "orbital eccentricity": 0.01671022, "orbit inclination": 0.00005,
            "orbit inclination.unit": "deg", "longitude of ascending node": -11.26064, "longitude of ascending node.unit": "deg",
            "longitude of perihelion": 102.94719, "longitude of perihelion.unit": "deg", "mean Longitude": 100.46435,
            "mean Longitude.unit": "deg"}
        return x[self]


    def npole_rotation(self, t):
        # t = Julian centuries from reference date
        x ={"right Ascension": 0.00 * 0.641 * t, "declination": 90.00 * 0.557 * t, "reference date(JD)":2451545.0}
        return x[self]


    def magnetosphere(self):
        # Re denotes Earth model radius, here defined to be 6,378 km
        # Model GSFC-1283, Geomagnetic Poles - Model WMM2020
        x = {"dipole field strength": 0.306, "dipole field strength.unit": "Gauss-Re^3", "dipole offset": 0.076, "dipole offset.unit": "Re",
             "surface (1 Re) field strength": {'N': 68, 'S': 146}, "surface_1 Re_field strength.unit": "Gauss",
             "geocentric dipole": [80.65,72.68], "magnetic north pole": {'N': 86.50, 'E': 164.04}}
        return x[self]


    def atmosphere(self):
        # Numbers do not add up to exactly 100% due to round off and uncertainty Water is highly variable, typically makes up about 1%
        x = {"surface pressure": 1014, "surface pressure.unit": "mb", "surface density": 1.217, "surface density.unit": "kg/m^3",
             "scale height": 8.5, "scale height.unit": "km", "total mass of atmosphere": 5.1 * 10 ** 18,
             "total mass of atmosphere.unit": "kg", "total mass of hydrosphere": 1.4 * 10 ** 21, "total mass of hydrosphere.unit": "unit",
             "average temperature": 288, "average temperature.unit": "K", "diurnal temperature range": [283,293],
             "diurnal temperature range.unit": "K", "wind speeds": [0,100], "wind speeds.unit": "m/s", "mean molecular weight": 28.97,
             "atmospheric composition_major(%)": {"Nitrogan%": 78.08,"Oxygen%": 20.95}, "atmospheric composition_minor(ppm)": {"Argon":9340,
                                    "Carbon Dioxide": 415, "Neon": 18.18, "Helium": 5.24, "CH4": 1.7, "Krypton": 1.14, "Hydrogen": 0.55}}
        return x[self]

