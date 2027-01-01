from methods.msise.msise00_class import *
from methods.msise.msise00 import *

def gtd7_runner(doy, alt, lat, lng, f107a, f107, ap, ap_a):
    output = [nrlmsise_output()]
    Input = [nrlmsise_input()]
    flags = nrlmsise_flags()
    aph = ap_array()

    for i in range(7):
        aph.a[i] = ap_a 
    flags.switches[0] = 0
    for i in range(1, 24): flags.switches[i] = 1 
    Input[0].doy = doy;
    # Input[i].year=2003         # without effect 
    Input[0].sec = 0.0;
    Input[0].alt = alt;
    Input[0].g_lat = lat;
    Input[0].g_long = lng;
    Input[0].lst = 0;
    Input[0].f107A = f107a
    Input[0].f107 = f107
    Input[0].ap = ap
    Input[0].ap_a = aph
    gtd7(Input[0], flags, output[0])

    # [He, O, N2, O2, Ar, density, H, N, Anoml, T(exosphere_K), T(K)]
    return [[output[0].d[j] for j in range(9)], [output[0].t[0], output[0].t[1]]]


if __name__ == '__main__':
    print(gtd7_runner(157, 100, 0, 0, 159, 160, 4.4, 4.4))
    
    
