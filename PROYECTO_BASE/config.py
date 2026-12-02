"""Convenciones compartidas: X largo, Y altura, Z ancho; metros y segundos."""
from ursina import Color
HL = 52.5
HW = 34.0
USE_LIGHTS = True
def rgb(r,g,b,a=255):
    return Color(r/255,g/255,b/255,a/255)
def cl(v,lo,hi):
    return max(lo,min(hi,v))
WHITE = rgb(245,245,245)
