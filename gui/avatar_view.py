"""OpenGL display widget for the HUD's 3D GLB bust."""

from __future__ import annotations

import numpy as np
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QSurfaceFormat
from PyQt6.QtOpenGL import (
    QOpenGLBuffer,
    QOpenGLFunctions_2_0,
    QOpenGLShader,
    QOpenGLShaderProgram,
    QOpenGLVersionFunctionsFactory,
    QOpenGLVersionProfile,
)
from PyQt6.QtOpenGLWidgets import QOpenGLWidget

from core.avatar_glb import GlbFaceAvatar

_GL_COLOR_BUFFER_BIT = 0x00004000
_GL_DEPTH_BUFFER_BIT = 0x00000100
_GL_DEPTH_TEST = 0x0B71
_GL_BLEND = 0x0BE2
_GL_SRC_ALPHA = 0x0302
_GL_ONE_MINUS_SRC_ALPHA = 0x0303
_GL_FLOAT = 0x1406
_GL_TRIANGLES = 0x0004
_GL_UNSIGNED_INT = 0x1405

_VERTEX_SHADER = """\
#version 120
attribute vec3 a_position;
attribute vec3 a_local_position;
attribute vec3 a_normal;
attribute vec3 a_color;
uniform float u_scale;
varying vec3 v_normal;
varying vec3 v_model_position;
varying vec3 v_local_position;
varying vec3 v_color;

void main() {
    float perspective = 4.6 / (4.6 - a_position.z);
    gl_Position = vec4(a_position.x * perspective * u_scale,
                       a_position.y * perspective * u_scale,
                       -a_position.z * 0.04, 1.0);
    v_normal = a_normal;
    v_model_position = a_position;
    v_local_position = a_local_position;
    v_color = a_color;
}
"""

_FRAGMENT_SHADER = """\
#version 120
uniform float u_mouth_open;
uniform float u_mouth_wide;
uniform float u_mouth_x;
uniform float u_mouth_y;
uniform float u_mouth_z;
uniform float u_mouth_width;
uniform float u_eye_x;
uniform float u_eye_y;
uniform float u_eye_width;
uniform float u_eye_height;
uniform float u_blink;
uniform float u_lids;
varying vec3 v_normal;
varying vec3 v_model_position;
varying vec3 v_local_position;
varying vec3 v_color;

void main() {
    vec3 normal = normalize(v_normal);
    vec3 view_direction = normalize(vec3(-v_model_position.x * 0.12,
                                         -v_model_position.y * 0.08,
                                         4.6 - v_model_position.z));
    vec3 key_light = normalize(vec3(-0.38, 0.68, 0.72));
    vec3 fill_light = normalize(vec3(0.65, 0.18, 0.56));
    float diffuse = 0.22 +
                    0.68 * max(dot(normal, key_light), 0.0) +
                    0.20 * max(dot(normal, fill_light), 0.0);
    float key_specular = pow(max(dot(reflect(-key_light, normal),
                                     view_direction), 0.0), 30.0);
    float fill_specular = pow(max(dot(reflect(-fill_light, normal),
                                      view_direction), 0.0), 18.0);
    vec3 f0 = mix(vec3(0.04), v_color, 0.52);
    vec3 color = v_color * diffuse +
                 f0 * (key_specular * 0.62 + fill_specular * 0.20);
    float rim = pow(1.0 - max(dot(normal, view_direction), 0.0), 3.0);
    color += vec3(0.015, 0.075, 0.11) * rim * 0.30;

    vec2 eye_delta = vec2(abs(v_local_position.x) - u_eye_x,
                          v_local_position.y - u_eye_y);
    float eye_front = smoothstep(0.30, 0.40, v_local_position.z);
    float opening = clamp(u_lids, 0.0, 1.0) *
                    (1.0 - clamp(u_blink, 0.0, 1.0));
    float closure = 1.0 - opening;
    float eye_region = 1.0 - smoothstep(
        1.0, 1.28,
        length(vec2(eye_delta.x / (u_eye_width * 1.25),
                    eye_delta.y / (u_eye_height * 1.35))));
    float lid_edge_offset = u_eye_height * (1.0 - closure) * 0.58;
    float lid_softness = max(0.001, u_eye_height * 0.10);
    float upper_lid = smoothstep(
        u_eye_y + lid_edge_offset - lid_softness,
        u_eye_y + lid_edge_offset + lid_softness,
        v_local_position.y
    );
    float lower_lid = 1.0 - smoothstep(
        u_eye_y - lid_edge_offset - lid_softness,
        u_eye_y - lid_edge_offset + lid_softness,
        v_local_position.y
    );
    float closed_lid = eye_region * min(1.0, upper_lid + lower_lid) *
                       closure * eye_front;
    float eye_u = eye_delta.x / u_eye_width;
    float lid_crease = 1.0 - smoothstep(
        0.0015, 0.006,
        abs(eye_delta.y - 0.002 * (1.0 - eye_u * eye_u)));
    float lid_shading = 0.94 + 0.06 *
                        clamp(eye_delta.y / u_eye_height, -1.0, 1.0);
    vec3 lid_color = vec3(0.40, 0.41, 0.42) * lid_shading;
    color = mix(color, lid_color, closed_lid);
    color = mix(color, vec3(0.23, 0.26, 0.28),
                lid_crease * closed_lid * 0.32);
    float iris_surface = smoothstep(0.02, 0.07, v_color.r) *
                         smoothstep(1.15, 1.45,
                                   v_color.r / max(v_color.g, 0.001)) *
                         (1.0 - smoothstep(0.25, 0.32, v_color.r));
    float sclera_surface = smoothstep(0.76, 0.82, v_color.r) *
                           smoothstep(0.74, 0.80, v_color.g);
    vec3 eye_half_vector = normalize(key_light + view_direction);
    float eye_specular = pow(max(dot(normal, eye_half_vector), 0.0), 36.0) *
                         max(iris_surface, sclera_surface) * opening *
                         eye_region;
    color += vec3(0.68, 0.65, 0.58) * eye_specular * 1.4;

    vec2 delta = vec2(v_model_position.x - u_mouth_x,
                      v_model_position.y - u_mouth_y);
    float spread = max(u_mouth_wide, 0.0);
    float roundness = max(-u_mouth_wide, 0.0);
    float radius_x = max(
        0.001, u_mouth_width * (0.39 + 0.14 * spread - 0.12 * roundness)
    );
    float radius_y = max(
        0.001, u_mouth_width *
        (0.006 + u_mouth_open *
         (0.25 + 0.035 * roundness - 0.055 * spread))
    );
    float mouth_x = abs(delta.x / radius_x);
    float mouth_side = pow(max(0.0, 1.0 - mouth_x * mouth_x), 0.55);
    float cupid_bow = 0.18 * exp(-pow(mouth_x / 0.18, 2.0));
    float upper_edge = radius_y * mouth_side * (1.0 - cupid_bow);
    float lower_edge = radius_y * mouth_side *
                       (1.0 + 0.12 * exp(-pow(mouth_x / 0.18, 2.0)));
    float mouth_interior = min(upper_edge - delta.y, delta.y + lower_edge);
    float cavity = smoothstep(-0.002, 0.002, mouth_interior);
    float mouth_front = smoothstep(
        u_mouth_z - 0.13, u_mouth_z - 0.035, v_model_position.z
    );
    float mouth_surface = (1.0 - smoothstep(
        u_mouth_width * 0.32, u_mouth_width * 0.50, abs(delta.x)
    )) * (1.0 - smoothstep(
        u_mouth_width * 0.18, u_mouth_width * 0.30, abs(delta.y)
    ));
    float strength = smoothstep(0.03, 0.13, u_mouth_open) *
                     mouth_front * mouth_surface;
    color = mix(color, vec3(0.025, 0.006, 0.010),
                cavity * strength * 0.98);
    float lip_edge = 1.0 - smoothstep(
        0.0015, 0.010, abs(mouth_interior)
    );
    color = mix(color, vec3(0.12, 0.055, 0.060),
                lip_edge * strength * mouth_front * mouth_surface * 0.45);

    float mouth_y = delta.y / max(radius_y * mouth_side, 0.002);
    float tongue = cavity *
                   (1.0 - smoothstep(0.10, 0.38, abs(mouth_y + 0.62))) *
                   (1.0 - smoothstep(0.35, 0.68, mouth_x)) *
                   smoothstep(0.20, 0.42, u_mouth_open);
    color = mix(color, vec3(0.22, 0.045, 0.055), tongue * strength * 0.58);
    gl_FragColor = vec4(color, 1.0);
}
"""


class GlbFaceView(QOpenGLWidget):
    """Render the posed GLB geometry without blocking the HUD's paint loop."""

    initialization_failed = pyqtSignal(str)

    def __init__(self, avatar: GlbFaceAvatar, parent=None) -> None:
        super().__init__(parent)
        self._avatar = avatar
        self._gl: QOpenGLFunctions_2_0 | None = None
        self._program: QOpenGLShaderProgram | None = None
        self._vertex_buffer: QOpenGLBuffer | None = None
        self._index_buffer: QOpenGLBuffer | None = None
        self._ready = False

        surface = QSurfaceFormat()
        surface.setVersion(2, 1)
        surface.setProfile(QSurfaceFormat.OpenGLContextProfile.CompatibilityProfile)
        surface.setAlphaBufferSize(8)
        surface.setDepthBufferSize(24)
        self.setFormat(surface)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, False)
        # Keep the transparent GL surface composited; menus use native children
        # so they can still stack above it on Windows.
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysStackOnTop)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAutoFillBackground(False)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        _, _, _, triangles = avatar.render_mesh()
        self._indices = np.ascontiguousarray(triangles.reshape(-1), dtype=np.uint32)

    def initializeGL(self) -> None:
        try:
            profile = QOpenGLVersionProfile()
            profile.setVersion(2, 0)
            profile.setProfile(QSurfaceFormat.OpenGLContextProfile.NoProfile)
            functions = QOpenGLVersionFunctionsFactory.get(profile, self.context())
            if not isinstance(functions, QOpenGLFunctions_2_0):
                raise RuntimeError("Qt did not provide OpenGL 2.0 functions")
            if not functions.initializeOpenGLFunctions():
                raise RuntimeError("OpenGL function initialization failed")
            self._gl = functions

            program = QOpenGLShaderProgram(self)
            if not program.addShaderFromSourceCode(
                    QOpenGLShader.ShaderTypeBit.Vertex, _VERTEX_SHADER):
                raise RuntimeError(f"Vertex shader failed: {program.log()}")
            if not program.addShaderFromSourceCode(
                    QOpenGLShader.ShaderTypeBit.Fragment, _FRAGMENT_SHADER):
                raise RuntimeError(f"Fragment shader failed: {program.log()}")
            program.bindAttributeLocation("a_position", 0)
            program.bindAttributeLocation("a_local_position", 1)
            program.bindAttributeLocation("a_normal", 2)
            program.bindAttributeLocation("a_color", 3)
            if not program.link():
                raise RuntimeError(f"Avatar shader program failed: {program.log()}")
            self._program = program

            vertices, normals, colors, _ = self._avatar.render_mesh()
            interleaved = np.empty((len(vertices), 12), dtype=np.float32)
            interleaved[:, :3] = vertices
            interleaved[:, 3:6] = vertices
            interleaved[:, 6:9] = normals
            interleaved[:, 9:] = colors

            vertex_buffer = QOpenGLBuffer(QOpenGLBuffer.Type.VertexBuffer)
            if not vertex_buffer.create() or not vertex_buffer.bind():
                raise RuntimeError("Could not create the avatar vertex buffer")
            vertex_buffer.setUsagePattern(QOpenGLBuffer.UsagePattern.DynamicDraw)
            vertex_buffer.allocate(interleaved.tobytes(), interleaved.nbytes)
            self._vertex_buffer = vertex_buffer

            index_buffer = QOpenGLBuffer(QOpenGLBuffer.Type.IndexBuffer)
            if not index_buffer.create() or not index_buffer.bind():
                raise RuntimeError("Could not create the avatar index buffer")
            index_buffer.allocate(self._indices.tobytes(), self._indices.nbytes)
            self._index_buffer = index_buffer

            self._gl.glEnable(_GL_DEPTH_TEST)
            self._gl.glEnable(_GL_BLEND)
            self._gl.glBlendFunc(_GL_SRC_ALPHA, _GL_ONE_MINUS_SRC_ALPHA)
            self._ready = True
        except Exception as exc:
            self.initialization_failed.emit(str(exc))

    def resizeGL(self, width: int, height: int) -> None:
        if self._gl is None:
            return
        ratio = self.devicePixelRatioF()
        self._gl.glViewport(0, 0, int(width * ratio), int(height * ratio))

    def paintGL(self) -> None:
        if not self._ready or self._gl is None or self._program is None:
            return
        self._gl.glClearColor(0.0, 0.0, 0.0, 0.0)
        self._gl.glClear(_GL_COLOR_BUFFER_BIT | _GL_DEPTH_BUFFER_BIT)

        vertices, _, colors, _ = self._avatar.render_mesh()
        posed, posed_normals = self._avatar.pose_mesh()
        interleaved = np.empty((len(vertices), 12), dtype=np.float32)
        interleaved[:, :3] = posed
        interleaved[:, 3:6] = vertices
        interleaved[:, 6:9] = posed_normals
        interleaved[:, 9:] = colors

        self._vertex_buffer.bind()
        self._vertex_buffer.write(0, interleaved.tobytes(), interleaved.nbytes)
        self._index_buffer.bind()
        self._program.bind()
        self._program.setUniformValue(self._program.uniformLocation("u_scale"), 0.91)
        self._program.setUniformValue(
            self._program.uniformLocation("u_mouth_open"), float(self._avatar._mouth)
        )
        self._program.setUniformValue(
            self._program.uniformLocation("u_mouth_wide"), float(self._avatar._wide)
        )
        mouth_center = self._avatar.mouth_center()
        self._program.setUniformValue(
            self._program.uniformLocation("u_mouth_x"), float(mouth_center[0])
        )
        self._program.setUniformValue(
            self._program.uniformLocation("u_mouth_y"), float(mouth_center[1])
        )
        self._program.setUniformValue(
            self._program.uniformLocation("u_mouth_z"), float(mouth_center[2])
        )
        self._program.setUniformValue(
            self._program.uniformLocation("u_mouth_width"),
            float(self._avatar._mouth_width),
        )
        self._program.setUniformValue(
            self._program.uniformLocation("u_eye_x"), float(self._avatar._eye_x)
        )
        self._program.setUniformValue(
            self._program.uniformLocation("u_eye_y"), float(self._avatar._eye_y)
        )
        self._program.setUniformValue(
            self._program.uniformLocation("u_eye_width"),
            float(self._avatar._eye_width),
        )
        self._program.setUniformValue(
            self._program.uniformLocation("u_eye_height"),
            float(self._avatar._eye_height),
        )
        self._program.setUniformValue(
            self._program.uniformLocation("u_blink"), float(self._avatar._blink)
        )
        self._program.setUniformValue(
            self._program.uniformLocation("u_lids"), float(self._avatar._lids)
        )
        self._program.enableAttributeArray(0)
        self._program.setAttributeBuffer(0, _GL_FLOAT, 0, 3, 12 * 4)
        self._program.enableAttributeArray(1)
        self._program.setAttributeBuffer(1, _GL_FLOAT, 3 * 4, 3, 12 * 4)
        self._program.enableAttributeArray(2)
        self._program.setAttributeBuffer(2, _GL_FLOAT, 6 * 4, 3, 12 * 4)
        self._program.enableAttributeArray(3)
        self._program.setAttributeBuffer(3, _GL_FLOAT, 9 * 4, 3, 12 * 4)
        self._gl.glDrawElements(_GL_TRIANGLES, int(self._indices.size),
                                _GL_UNSIGNED_INT, None)

        self._program.disableAttributeArray(0)
        self._program.disableAttributeArray(1)
        self._program.disableAttributeArray(2)
        self._program.disableAttributeArray(3)
        self._program.release()
        self._index_buffer.release()
        self._vertex_buffer.release()
