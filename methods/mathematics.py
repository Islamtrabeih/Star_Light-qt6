from math import *

# Constants
mu = 398600                                  # Standard gravitational parameter
J2 = 0.00108263                              # second zonal coefficient
Re = 6378                                    # earth radius
we = (2 * pi + 2 * pi/365.26)/(24 * 3600)    # angular velocity

class Operation:
    
    def __init__():
        pass
    

    def linspace(start, stop, n):
        r''' devides any range to n times. it takes 3 positional arguments
        1.start : the initial start value
        2.stop  : the final end value
        3.n     : the steps between start - stop
        '''
        h = (stop - start) / (n - 1)
        x = []
        for i in range(n):
            y = start + h * i
            x.append(y)
        return x


    def _mulit(x, matrix):
      return [x*i for i in matrix]


    def _divit(x, matrix):
      return [i/x for i in matrix]


    def _addit(x, matrix):
      return [i+x for i in matrix]


    def _subit(x, matrix):
      return [i-x for i in matrix]


    def norm(r):
        r''' find the norm of the 3 dim_[x, y, z] vector. it takes one positional argument of a 3 elements matrix.'''
        assert type(r) == list, 'the vector must be a list of 3 items [x, y, z]'
        n = sqrt((r[0]**2) + (r[1]**2) + (r[2]**2))
        return n


    def matrix_value(matrix):
        r''' find the matrix[3x3] determinant value, it takes one positional argument of a [3x3]matrix'''
        assert type(matrix) == list, 'the matrix must be a list of 3x3'

        ele1 = matrix[0][0] * (matrix[1][1] * matrix[2][2] - matrix[2][1] * matrix[1][2])
        ele2 = matrix[0][1] * (matrix[1][0] * matrix[2][2] - matrix[2][0] * matrix[1][2])
        ele3 = matrix[0][2] * (matrix[1][0] * matrix[2][1] - matrix[2][0] * matrix[1][1])
        return ele1 - ele2 + ele3


    def matrix_product(matrix1, matrix2):
        r'''normal matrices product.it takes two positional argument of a [3x3]matrices'''
        assert type(matrix1) == list, 'the matrix must be a list of 3x3'
        assert type(matrix2) == list, 'the matrix must be a list of 3x3'

        result = [[sum(a * b for a, b in zip(X_row, Y_col)) for Y_col in zip(*matrix2)] for X_row in matrix1]
        return result


    def dot_product(a_vector, b_vector):
        r'''vectors dot product, it takes two positional argument of a 3 items lists'''
        assert type(a_vector) == list, 'the radius vector must be a list of 3 items [x, y, z]'
        assert type(b_vector) == list, 'the velocity must be a list of 3 items [x, y, z]'
        
        return sum([an * bn for an, bn in zip(a_vector, b_vector)])


    def cross_product(a, b):
        r''' vectors cross product, it takes two positional argument of a 3 items lists'''
        assert type(a) == list, 'the radius vector must be a list of 3 items [x, y, z]'
        assert type(b) == list, 'the velocity must be a list of 3 items [x, y, z]'
        
        c = [a[1]*b[2] - a[2]*b[1],
            a[2]*b[0] - a[0]*b[2],
            a[0]*b[1] - a[1]*b[0]]
        return c 



class RK_ODE():
  def __init__(self, formula):
    self.formula = formula


  def f(self, t, r, v = None):
    f = eval(self.formula)
    return f


  # Finds value of y for a given x using step size hwhile and initial value y0 at x0.
  def od1_rungeKutta(self, x0, y0, x, h):
    # Count number of iterations using step sizes
    n = int((x - x0)/h)
    # Iterate for number of iterations
    y = y0
    for i in range(1, n + 1):
      "Apply Runge Kutta Formulas to find next value of y"
      k1 = h * self.f(x0, y)
      k2 = h * self.f(x0 + 0.5 * h, y + 0.5 * k1)
      k3 = h * self.f(x0 + 0.5 * h, y + 0.5 * k2)
      k4 = h * self.f(x0 + h, y + k3)
      # Update next value of y
      y = y + (1.0 / 6.0)*(k1 + 2 * k2 + 2 * k3 + k4)
      # Update next value of x
      x0 = x0 + h
    return y


  def od2_rungeKutta(self, t, r0, v0, dt, *args):
    r, v = r0, v0
    dv1 = dt * self.f(t, r, v)
    dr1 = dt * v
    dv2 = dt * self.f(t + dt/2, r + dr1/2, v + dv1/2)
    dr2 = dt * (v + dv1/2)
    dv3 = dt * self.f(t + dt/2, r + dr2/2, v + dv2/2)
    dr3 = dt * (v + dv2/2)
    dv4 = dt * self.f(t + dt, r + dr3, v + dv3)
    dr4 = dt * (v + dv3)
    t = t + dt
    r = r + (dr1 + 2 * dr2 + 2 * dr3 + dr4)/6
    v = v + (dv1 + 2 * dv2 + 2 * dv3 + dv4)/6
    return r, v
