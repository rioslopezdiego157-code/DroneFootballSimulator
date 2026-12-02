"""Convenciones compartidas: X largo, Y altura, Z ancho; metros y segundos."""
from pathlib import Path

from panda3d.core import PNMImage, SamplerState, StringStream, Texture as PandaTexture
from ursina import Color, Texture
HL = 52.5
HW = 34.0
USE_LIGHTS = True
DOME_ROOF_OBSTACLE = 'Cúpula del estadio'
def rgb(r,g,b,a=255):
    return Color(r/255,g/255,b/255,a/255)
def cl(v,lo,hi):
    return max(lo,min(hi,v))
WHITE = rgb(245,245,245)


def load_surface_texture(filename, anisotropy=1):
    image = PNMImage()
    data = Path(__file__).with_name(filename).read_bytes()
    if not image.read(StringStream(data)):
        raise ValueError(f'Textura inválida: {filename}')
    texture = PandaTexture(filename)
    texture.load(image)
    texture.generateRamMipmapImages()
    texture.setMagfilter(SamplerState.FT_linear)
    texture.setAnisotropicDegree(anisotropy)
    return Texture(texture, filtering='mipmap')
