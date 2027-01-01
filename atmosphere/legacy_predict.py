from datetime import datetime
from methods.smoothing import *
from methods.sarima import *
from methods.arima import *
from methods.load import *
from numpy import array


class AtmospherePrediction:
    r'''
    The AtmospherePrediction Class predict the data by using smoothing, lagrange, ML, and DL forecasting methods. 
    The Class take four positional arguments:
    1. height : the elevation height above see level from 100 km to 1000 km with step sizes 50 km.
    2. yy : the year from 1996 to 2031.
    3  mm : the month.
    4. xx : the property 
            ["Density", "Temperature", "Atomic Oxygen", "Oxygen", "Atomic Nitrogen", "Nitrogen", "Helium", "Hydrogen"].
    The class has four methods, take two positional arguments :
    1. season : the length of the season in data steps. [144 for monthly data]
    2. itr : the number of loops to find the best Coefficients and the minimum error; 
             the higher itr the most accurate and longer time.
    Usage:
    atmo = AtmospherePrediction(1000, 2025, 8, 'Temperature')
    print(atmo .l_HtmlPlot(144, 20))
    '''
    def __init__(self, height, yy, mm, xx):
        self.height = height
        self.yy = yy
        self.mm = mm
        self.xx = xx
        self.units = {"Density":"(g/cm³)", "Temperature":"(keliven)", "Atomic Oxygen":"(atom/cm³)", "Oxygen":"(particle/cm³)", "Atomic Nitrogen":"(atom/cm³)", "Nitrogen":"(particle/cm³)", "Helium":"(atom/cm³)", "Hydrogen":"(atom/cm³)", "Argon":"(atom/cm³)"}
        self.prop = {"Argon":"Atm_Ar", "Density":"Atm_Density", "Temperature":"Atm_T", "Atomic Oxygen":"Atm_aO", "Oxygen":"Atm_O", "Atomic Nitrogen":"Atm_aN", "Nitrogen":"Atm_N", "Helium":"Atm_He", "Hydrogen":"Atm_H"}
        assert self.xx in self.prop, 'the property not exist it must be one of ["Argon", "Density", "Temperature", "Atomic Oxygen", "Oxygen", "Atomic Nitrogen", "Nitogen", "Helium", "Hydrogen"]'
        assert self.height <= 1000 , 'the height is out of range it must be in range of [100 : 1000]'
        assert self.height >= 100 , 'the height is out of range it must be in range of [100 : 1000]'
        assert self.yy <= 2035 , 'the year is out of range it must be in range of [1996 : 2030]'
        assert self.yy >= 1996 , 'the year is out of range it must be in range of [1996 : 2030]'
        assert self.mm <= 12 , 'the month is out of range it must be in range of [1 : 12]'
        assert self.mm >= 1 , 'the month is out of range it must be in range of [1 : 12]'


    def smooth_Prediction(self, season, itr):
        r'''
        this function using triple smooth exponential to spot and predict data and returns desired data till the input date;
        it returns:
        data_value = the data value at the input date 
        x[1]       = the series of data from 1966 till the input date 
        maximum    = the maximum value in the series 
        maximum_d  = the date of the maximum value 
        before_after = the indication of the sort is before 2020 or prediction after it
        x[0]       = the series of date from 1966 till the input date 
        it takes two positional arguments:
        season is the length of the season which is 144 for monthly data and 4490 for daily data;
        itr is the iteration steps and must be higher or equal to 10;
        '''
        data = Data(f'data/{self.prop[self.xx]}.csv').loadfile()
        x, y= [[], []], [[], []]                                                               # date / data
        yy, mm = int(self.yy), int(self.mm)
        rr = (yy - 1996) * 12 + mm + 1                                                         # find the row based on input date
        
        if rr < len(data):                                                                     # append data and date to list x
            x[0] = [datetime.strptime(i[0], "%d/%m/%Y") for i in data[1:rr]]
            x[1] = [float(i[int(self.height/50 - 1)]) for i in data[1:rr]]
        elif rr > len(data):
            x[0] = [datetime.strptime(i[0], "%d/%m/%Y") for i in data[1:]]
            x[1] = [float(i[int(self.height/50 - 1)]) for i in data[1:]]
            a = parameters(x[1], season, int(itr), rr - len(data))                             # predict x and append values
            x[1], y[1] = a[4], a[3]
        
        future = Date(x[0][-1]).monthly(len(a[3]))
        x[0].extend(future), y[0].extend(future)                                               # appending the new dates
        observation = x[1][rr-2]
        maximum = max(x[1])
        maximum_date = x[0][x[1].index(maximum)]
        return {'observation':observation, 'date':x[0], 'data':x[1], 'f_date':y[0], 'f_data':y[1], 'max':maximum, 'max_d':maximum_date}

    def arima_Prediction(self, season, itr):
        r'''
        this function using ARIMA to spot and predict data and returns desired data till the input date;
        it returns:
        observation = the data value at the input date 
        x[1]        = the series of data from 1966 till the input date 
        x[0]        = the series of date from 1966 till the input date 
        y[0]        = the series of prediction dates
        y[1]        = the series of prediction data
        maximum     = the maximum value in the series 
        maximum_d   = the date of the maximum value 
        it takes three positional arguments:
        p : moving average parameter, 
        d : differencing parameter, 
        q : auto regression parameter.
        '''
        data = Data(f'data/{self.prop[self.xx]}.csv').loadfile()
        x, y= [[], []], [[], []]                                                               # date / data
        yy, mm = int(self.yy), int(self.mm)
        rr = (yy - 1996) * 12 + mm + 1                                                         # find the row based on input date
        
        if rr < len(data):                                                                     # append data and date to list x
            x[0] = [datetime.strptime(i[0], "%d/%m/%Y") for i in data[1:rr]]
            x[1] = [float(i[int(self.height/50 - 1)]) for i in data[1:rr]]
            observation = x[1][-1]
        elif rr > len(data):
            x[0] = [datetime.strptime(i[0], "%d/%m/%Y") for i in data[1:]]
            x[1] = [float(i[int(self.height/50 - 1)]) for i in data[1:]]
            arima = ARIMA(q, d, p)
            pred = arima.fit(array(x[1]))
            pred = arima.forecast(array(x[1]), rr - len(data[0]))            
            x[1].extend(pred), y[1].extend(pred)
            observation = y[1][-1]
        
        future = Date(x[0][-1]).monthly(len(a[3]))
        x[0].extend(future), y[0].extend(future)                                               # appending the new dates
        maximum = max(x[1])
        maximum_date = x[0][x[1].index(maximum)]
        return {'observation':observation, 'date':x[0], 'data':x[1], 'f_date':y[0], 'f_data':y[1], 'max':maximum, 'max_d':maximum_date}
    
    
    def sarima_Prediction(self, season, itr):
        r'''
        this function using ARIMA to spot and predict data and returns desired data till the input date;
        it returns:
        observation = the data value at the input date 
        x[1]        = the series of data from 1966 till the input date 
        x[0]        = the series of date from 1966 till the input date 
        y[0]        = the series of prediction dates
        y[1]        = the series of prediction data
        maximum     = the maximum value in the series 
        maximum_d   = the date of the maximum value 
        it takes three positional arguments:
        p : moving average parameter. 
        d : differencing parameter.
        q : auto regression parameter.
        P : seasonal moving average parameter.
        D : seasonal differencing parameter.
        Q : seasonal auto regression parameter.
        s : seasonality parameter.
        '''
        data = Data(f'data/{self.prop[self.xx]}.csv').loadfile()
        x, y= [[], []], [[], []]                                                               # date / data
        yy, mm = int(self.yy), int(self.mm)
        rr = (yy - 1996) * 12 + mm + 1                                                         # find the row based on input date
        
        if rr < len(data):                                                                     # append data and date to list x
            x[0] = [datetime.strptime(i[0], "%d/%m/%Y") for i in data[1:rr]]
            x[1] = [float(i[int(self.height/50 - 1)]) for i in data[1:rr]]
        elif rr > len(data):
            x[0] = [datetime.strptime(i[0], "%d/%m/%Y") for i in data[1:]]
            x[1] = [float(i[int(self.height/50 - 1)]) for i in data[1:]]
            sarima = SARIMA((p, d, q), (P, D, Q, s))
            pred = sarima.fit(array(x[1]))
            pred = sarima.predict(rr - len(data[0]))
            x[1].extend(pred), y[1].extend(pred) 
        
        future = Date(x[0][-1]).monthly(len(a[3]))
        x[0].extend(future), y[0].extend(future)                                               # appending the new dates
        observation = x[1][rr-2]
        maximum = max(x[1])
        maximum_date = x[0][x[1].index(maximum)]
        return {'observation':observation, 'date':x[0], 'data':x[1], 'f_date':y[0], 'f_data':y[1], 'max':maximum, 'max_d':maximum_date}
    
    
    def lagrange_Prediction(self, season, itr):
        r'''
        this function using lagrange to spot and predict data and returns desired data till the input date;
        it returns:
        data_value = the data value at the input date 
        x[1]       = the series of data from 1966 till the input date 
        maximum    = the maximum value in the series 
        maximum_d  = the date of the maximum value 
        before_after = the indication of the sort is before 2020 or prediction after it
        x[0]       = the series of date from 1966 till the input date 
        it takes two positional arguments:
        season is the length of the season which is 144 for monthly data and 4490 for daily data;
        itr is the iteration steps and must be higher or equal to 10;
        '''
        atlist = data = Data(f'data/{self.prop[self.xx]}.csv').loadfile()
        snlist = Data(f'data/SSN_relative.csv').loadfile()
        x = [[], [], []]
        yy, mm = int(self.yy), int(self.mm)
        rr = (yy - 1996) * 12 + mm + 1
        
        if rr < len(atlist):                                                 # append data and date to list x
            x[0] = [float(i[1]) for i in snlist[1:rr]]
            x[1] = [float(i[int(self.height/50 - 1)]) for i in atlist[1:rr]]
            x[2] = [datetime.strptime(i[0], "%d/%m/%Y") for i in atlist[1:rr]]
        elif rr > len(atlist):
            x[0] = [float(i[1]) for i in snlist[1:]]
            x[1] = [float(i[int(self.height/50 - 1)]) for i in atlist[1:]]
            x[2] = [datetime.strptime(i[0], "%d/%m/%Y") for i in atlist[1:]]
            a = parameters(x[0], season, int(itr), rr - len(atlist))          # predict x and append values
            for i in range(len(a[3])) : x[0].append(a[3][i])
            for i in range(len(a[3])):                                        # appending the new dates
                l = Lagrange(x[0][0:len(x[1])] , x[1], int(a[3][i])).try_interpolation()
                x[1].append(l)
                
        future = Date(x[2][-1]).monthly(len(a[3]))
        x[2].extend(future)                                                   # appending the new dates
        observation = x[1][rr-2]
        maximum = max(x[1])
        maximum_date = x[0][x[1].index(maximum)]
        return {'observation':observation, 'date':x[0], 'data':x[1], 'f_date':y[0], 'f_data':y[1], 'max':maximum, 'max_d':maximum_date}


    def d_SeasonPrediction(self):
        pass


    def data_info(self, rep, season=None, itr=None, arima=None, sarima=None):
        r''' returns the formatted text for prediction methods output 
        it takes four positional arguments:
        season is the length of the season which is 144 for monthly data and 4490 for daily data;
        itr is the iteration steps and must be higher or equal to 10;
        method which is one of four [T.S.E, Lagrange, ML, DL]
        rep is a shortcut for report which returns a summarized report else will return a detailed one.
        '''
        variable = None
        if season != None:
            predict = self.smooth_Prediction(season, itr)
        elif arima != None:
            predict = self.arima_Prediction(arima[0], arima[1], arima[2])
        elif sarima != None:
            predict = self.sarima_Prediction(sarima[0], sarima[1], sarima[2], sarima[3], sarima[4], sarima[5], sarima[6])

        report = f"The {self.xx} at {self.yy}-{self.mm} => {variable['observation']} {self.units[self.xx]} \n" \
                    f"The Maximum {self.xx} => {variable['max']} {self.units[self.xx]} \n" \
                    f"occurrence in {variable['max_d']} \n" \
                    f"The Data per Month => {variable['data']} \n" \
                    f" \n"
        if rep == 'report':
            report = f"The {self.xx} at {self.yy}-{self.mm} => {variable['observation']} {self.units[self.xx]} \n" \
                    f"The Maximum {self.xx} => {variable['max']} {self.units[self.xx]} \n" \
                    f"occurrence in {variable['max_d']} \n" \
                    f" \n"
            return report
        else:
            return report


# print(AtmospherePrediction(1000, 2025, 8, 'Temperature').data_info(144, 20, 'lagrange'))
