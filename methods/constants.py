from math import pi
'''
mu              - gravitational parameter (km^3/s^2)
deg             - factor that converts degrees to radians
J2              - second zonal harmonic
Re              - earth’s radius (km)
we              - earth’s angular velocity (rad/s)
rP              - perigee of orbit (km)
rA              - apogee of orbit (km)
TA,TAo          - true anomaly, initial true anomaly of satellite (rad)
RA, RAo	        - right ascension, initial right ascension of the node (rad)
incl	        - orbit inclination (rad)
wp, wpo	        - argument of perigee, initial argument of perigee (rad)
Wo	            - Right ascensions of ascending node(rad)
n_periodsa	    - number of periods for which ground track is to be plotted
a	            - semimajor axis of orbit (km)
T	            - period of orbit (s)
e	            - eccentricity of orbit
h	            - angular momentum of orbit (km^2/s)
E, Eo	        - eccentric anomaly, initial eccentric anomaly (rad)
M, Mo	        - mean anomaly, initial mean anomaly (rad)
to, tf	        - initial and final times for the ground track (s)
fac	            - common factor in Equations 4.53 and 4.53
RAdot	        - rate of regression of the node (rad/s)
wpdot	        - rate of advance of perigee (rad/s)
times	        - times at which ground track is plotted (s)
ra	            - vector of right ascensions of the spacecraft (deg)
dec	            - vector of declinations of the spacecraft (deg)
TA	            - true anomaly (rad)
r	            - perifocal position vector of satellite (km)
R	            - geocentric equatorial position vector (km)
R1	            - DCM for rotation about z through RA
R2	            - DCM for rotation about x through incl
R3	            - DCM for rotation about z through wp
QxX	            - DCM for rotation from perifocal to geocentric equatorial
Q	            - DCM for rotation from geocentric equatorial into earth-fixed frame
r_rel	        - position vector in earth-fixed frame (km)
alpha	        - satellite right ascension (deg)
delta	        - satellite declination (deg)
n_curves	    - number of curves comprising the ground track plot
ra	            - cell array containing the right ascensions for each of the curves comprising the ground track plot
dec	            - cell array containing the declinations for each of the curves comprising the ground track plot
l, m, n         - direction cosines of r
eps             - a small number below which the eccentricity is considered to be zero
'''

# Constants
mu = 398600.4418                             # Standard gravitational parameter
J2 = 0.00108263                              # second zonal coefficient
Re = 6378                                    # earth radius
we = (2 * pi + 2 * pi/365.26)/(24 * 3600)    # angular velocity
p = 0
C_D = 2.2
     
# mu = ((5.972 * (10 ** 24)) + mass) * (6.6743 * (10 ** (-11))) * 10 ** (-9)
