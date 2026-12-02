"""Antialiasing de la cámara 3D, con un modo alternativo sin MSAA."""
from panda3d.core import AntialiasAttrib, loadPrcFileData
from ursina import Shader, camera


FXAA = Shader(
    name='simulator_fxaa', language=Shader.GLSL,
    vertex='''
#version 140
uniform mat4 p3d_ModelViewProjectionMatrix;
in vec4 p3d_Vertex;
in vec2 p3d_MultiTexCoord0;
out vec2 uv;
void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    uv = p3d_MultiTexCoord0;
}
''',
    fragment='''
#version 140
uniform sampler2D tex;
in vec2 uv;
out vec4 frag_color;

float luma(vec3 rgb) {
    return dot(rgb, vec3(0.299, 0.587, 0.114));
}

void main() {
    vec2 pixel = 1.0 / vec2(textureSize(tex, 0));
    vec4 center = texture(tex, uv);
    float m = luma(center.rgb);
    float nw = luma(texture(tex, uv + pixel * vec2(-1, -1)).rgb);
    float ne = luma(texture(tex, uv + pixel * vec2( 1, -1)).rgb);
    float sw = luma(texture(tex, uv + pixel * vec2(-1,  1)).rgb);
    float se = luma(texture(tex, uv + pixel * vec2( 1,  1)).rgb);
    float low = min(m, min(min(nw, ne), min(sw, se)));
    float high = max(m, max(max(nw, ne), max(sw, se)));

    // Avoid filtering low-contrast textures such as grass.
    if (high - low < max(0.045, 0.12 * high)) {
        frag_color = center;
        return;
    }

    vec2 direction = vec2((sw + se) - (nw + ne), (nw + sw) - (ne + se));
    float reduce = max((nw + ne + sw + se) / 32.0, 1.0 / 128.0);
    direction = clamp(direction / (min(abs(direction.x), abs(direction.y)) + reduce),
                      vec2(-6), vec2(6)) * pixel;
    vec3 narrow = 0.5 * (texture(tex, uv - direction / 6.0).rgb +
                         texture(tex, uv + direction / 6.0).rgb);
    vec3 wide = 0.5 * narrow + 0.25 * (texture(tex, uv - direction * 0.5).rgb +
                                       texture(tex, uv + direction * 0.5).rgb);
    float filtered_luma = luma(wide);
    frag_color = vec4(filtered_luma < low || filtered_luma > high ? narrow : wide, center.a);
}
''',
)


def configure_rendering():
    loadPrcFileData('simulator-rendering', 'framebuffer-multisample 1\nmultisamples 4')


def configure_antialiasing(app):
    samples = app.win.getFbProperties().getMultisamples()
    if samples:
        app.render.setAntialias(AntialiasAttrib.MMultisample)
        print(f'Antialiasing: MSAA {samples}x')
    else:
        # This affects the scene camera. The HUD has its own display region.
        camera.shader = FXAA
        camera.ui_display_region.setClearDepthActive(True)
        print('Antialiasing: FXAA')
