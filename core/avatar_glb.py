"""Material-colored, audio-posed rendering of the supplied GLB bust."""

from __future__ import annotations

import json
import math
import struct
from pathlib import Path

import numpy as np
from PyQt6.QtGui import QImage

from core.avatar import HoloAvatar

_ASSET_DIR = Path(__file__).resolve().parents[1] / "assets" / "avatar"
_GLB_PATH = _ASSET_DIR / "img_20261212.glb"
_MOUTH_Y = -0.10
_MOUTH_Z = 0.68
_CHIN_Y = -0.43
_EYE_X = 0.26
_EYE_Y = 0.27
_EYE_WIDTH = 0.09
_EYE_HEIGHT = 0.060
_JAW_PIVOT = (0.0, -0.10, -0.35)
_JAW_ANGLE = 0.12
_MOUTH_WIDTH = 0.36


def _read_glb(path: Path) -> tuple[dict, bytes]:
    data = path.read_bytes()
    if len(data) < 20:
        raise ValueError(f"GLB file is truncated: {path}")
    magic, version, declared_size = struct.unpack_from("<4sII", data)
    if magic != b"glTF" or version != 2 or declared_size != len(data):
        raise ValueError(f"Unsupported or invalid GLB header: {path}")

    document = None
    binary = None
    offset = 12
    while offset + 8 <= len(data):
        chunk_size, chunk_type = struct.unpack_from("<II", data, offset)
        offset += 8
        end = offset + chunk_size
        if end > len(data):
            raise ValueError("GLB chunk extends beyond the file")
        if chunk_type == 0x4E4F534A:
            document = json.loads(data[offset:end].decode("utf-8"))
        elif chunk_type == 0x004E4942:
            binary = data[offset:end]
        offset = end
    if document is None or binary is None:
        raise ValueError("GLB must contain JSON and binary chunks")
    return document, binary


def _read_accessor(document: dict, binary: bytes, index: int,
                   component_type: int, shape: str) -> np.ndarray:
    accessor = document["accessors"][index]
    if accessor.get("componentType") != component_type or accessor.get("type") != shape:
        raise ValueError(f"Unexpected GLB accessor layout at index {index}")
    components = {"SCALAR": 1, "VEC2": 2, "VEC3": 3}.get(shape)
    dtype = {5125: np.dtype("<u4"), 5126: np.dtype("<f4")}.get(component_type)
    if components is None or dtype is None or "sparse" in accessor:
        raise ValueError(f"Unsupported GLB accessor at index {index}")
    view = document["bufferViews"][accessor["bufferView"]]
    stride = int(view.get("byteStride", components * dtype.itemsize))
    if stride < components * dtype.itemsize:
        raise ValueError(f"Invalid GLB accessor stride at index {index}")
    offset = int(view.get("byteOffset", 0)) + int(accessor.get("byteOffset", 0))
    count = int(accessor["count"])
    if count <= 0 or offset + (count - 1) * stride + components * dtype.itemsize > len(binary):
        raise ValueError(f"GLB accessor is outside its binary buffer at index {index}")
    if components == 1:
        return np.ndarray((count,), dtype=dtype, buffer=binary, offset=offset,
                          strides=(stride,)).copy()
    return np.ndarray((count, components), dtype=dtype, buffer=binary, offset=offset,
                      strides=(stride, dtype.itemsize)).copy()


def _texture_vertex_colors(
    document: dict,
    binary: bytes,
    primitive: dict,
    texcoords: np.ndarray,
) -> np.ndarray:
    material_index = primitive.get("material")
    materials = document.get("materials", [])
    if material_index is None or material_index >= len(materials):
        raise ValueError("The face GLB must assign a base-color material")
    material = materials[material_index]
    pbr = material.get("pbrMetallicRoughness", {})
    factor = np.asarray(pbr.get("baseColorFactor", (1.0, 1.0, 1.0, 1.0)),
                        dtype=np.float32)[:3]
    texture_info = pbr.get("baseColorTexture")
    if texture_info is None:
        return np.tile(factor, (len(texcoords), 1))

    textures = document.get("textures", [])
    texture_index = int(texture_info["index"])
    if texture_index >= len(textures):
        raise ValueError("The face GLB references a missing base-color texture")
    texture = textures[texture_index]
    image_index = texture.get("source")
    if image_index is None:
        image_index = texture.get("extensions", {}).get(
            "EXT_texture_webp", {}
        ).get("source")
    images = document.get("images", [])
    if image_index is None or image_index >= len(images):
        raise ValueError("The face GLB base-color texture has no image")
    image_info = images[image_index]
    if "bufferView" not in image_info:
        raise ValueError("The face GLB base-color image must be embedded")
    image_view = document["bufferViews"][image_info["bufferView"]]
    image_start = int(image_view.get("byteOffset", 0))
    image_data = binary[image_start:image_start + int(image_view["byteLength"])]
    image = QImage.fromData(image_data)
    if image.isNull():
        raise ValueError("Could not decode the face GLB base-color image")
    image = image.convertToFormat(QImage.Format.Format_RGBA8888)
    width, height = image.width(), image.height()
    pixels_ptr = image.bits()
    pixels_ptr.setsize(image.sizeInBytes())
    pixels = np.frombuffer(pixels_ptr, dtype=np.uint8).reshape(
        height, image.bytesPerLine() // 4, 4
    )[:, :width, :3]

    x = np.clip(np.rint(texcoords[:, 0] * (width - 1)).astype(np.int32),
                0, width - 1)
    y = np.clip(np.rint(texcoords[:, 1] * (height - 1)).astype(np.int32),
                0, height - 1)
    return np.ascontiguousarray(pixels[y, x].astype(np.float32) / 255.0 * factor)


def _vertex_normals(vertices: np.ndarray, triangles: np.ndarray) -> np.ndarray:
    faces = vertices[triangles]
    face_normals = np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0])
    normals = np.zeros_like(vertices)
    for corner in range(3):
        np.add.at(normals, triangles[:, corner], face_normals)
    lengths = np.linalg.norm(normals, axis=1)
    invalid = lengths < 1e-8
    normals[~invalid] /= lengths[~invalid, None]
    normals[invalid] = (0.0, 0.0, 1.0)
    return np.ascontiguousarray(normals)


class GlbFaceAvatar(HoloAvatar):
    """Render the supplied mesh with materials and speech-driven facial motion."""

    def __init__(self) -> None:
        super().__init__()
        document, binary = _read_glb(_GLB_PATH)
        meshes = document.get("meshes", [])
        if len(meshes) != 1 or len(meshes[0].get("primitives", [])) != 1:
            raise ValueError("The HUD GLB must contain one mesh primitive")
        primitive = meshes[0]["primitives"][0]
        if primitive.get("mode", 4) != 4 or "indices" not in primitive:
            raise ValueError("The HUD GLB must use indexed triangles")

        mesh_vertices = _read_accessor(
            document, binary, primitive["attributes"]["POSITION"], 5126, "VEC3"
        ).astype(np.float32, copy=False)
        if "TEXCOORD_0" in primitive["attributes"]:
            mesh_texcoords = _read_accessor(
                document, binary, primitive["attributes"]["TEXCOORD_0"], 5126, "VEC2"
            ).astype(np.float32, copy=False)
            mesh_colors = _texture_vertex_colors(
                document, binary, primitive, mesh_texcoords
            )
        else:
            mesh_colors = self._make_material_colors(mesh_vertices)

        mesh_triangles = _read_accessor(
            document, binary, primitive["indices"], 5125, "SCALAR"
        ).astype(np.int32, copy=False).reshape(-1, 3)
        if int(mesh_triangles.max()) >= len(mesh_vertices):
            raise ValueError("The HUD GLB contains an out-of-range vertex index")

        if "NORMAL" in primitive["attributes"]:
            mesh_normals = _read_accessor(
                document, binary, primitive["attributes"]["NORMAL"], 5126, "VEC3"
            ).astype(np.float32, copy=False)
            lengths = np.linalg.norm(mesh_normals, axis=1)
            mesh_normals /= np.maximum(lengths[:, None], 1e-8)
        else:
            mesh_normals = _vertex_normals(mesh_vertices, mesh_triangles)

        model_scale = 1.962 / float(np.ptp(mesh_vertices[:, 1]))
        mesh_vertices = np.ascontiguousarray(mesh_vertices * model_scale)
        self._vertices = mesh_vertices
        self._normals = mesh_normals
        self._colors = mesh_colors
        self._triangles = mesh_triangles
        self._mouth_x = 0.0
        self._mouth_y = _MOUTH_Y
        self._mouth_width = _MOUTH_WIDTH
        self._eye_x = _EYE_X
        self._eye_y = _EYE_Y
        self._eye_width = _EYE_WIDTH
        self._eye_height = _EYE_HEIGHT
        self._jaw_weights = self._make_jaw_weights()
        self.SPAN = float(np.ptp(mesh_vertices[:, 1]))

    @staticmethod
    def _make_material_colors(vertices: np.ndarray) -> np.ndarray:
        x, y = vertices[:, 0], vertices[:, 1]
        blend = np.clip((y + 0.64) / 0.30, 0.0, 1.0)
        head = blend * blend * (3.0 - 2.0 * blend)
        edge = np.clip(np.abs(x) * 1.25, 0.0, 1.0)[:, None]

        face = np.tile(np.array((0.58, 0.61, 0.63), dtype=np.float32),
                       (len(vertices), 1))
        face *= (0.90 + 0.10 * np.clip((y + 0.4) / 1.3, 0.0, 1.0))[:, None]
        armor = (np.array((0.035, 0.075, 0.14), dtype=np.float32) * (1.0 - edge)
                 + np.array((0.075, 0.22, 0.30), dtype=np.float32) * edge)
        return np.ascontiguousarray(
            face * head[:, None] + armor * (1.0 - head[:, None])
        )

    def _make_jaw_weights(self) -> np.ndarray:
        x, y, z = self._vertices.T
        jaw = np.clip((_MOUTH_Y - y) / (_MOUTH_Y - _CHIN_Y), 0.0, 1.0) ** 0.8
        body_fade = np.clip((y - (_CHIN_Y - 0.18)) / 0.18, 0.0, 1.0)
        front = np.clip(0.30 + 0.85 * (z / 0.55), 0.0, 1.0)
        jaw *= body_fade * front * np.exp(-((x / 0.68) ** 4))

        lower_lip = np.exp(-((y - (_MOUTH_Y - 0.035)) / 0.06) ** 2)
        lower_lip *= np.exp(-((x / 0.22) ** 2)) * front
        jaw = np.maximum(jaw, lower_lip * 0.82)
        return np.ascontiguousarray(np.clip(jaw, 0.0, 1.0), dtype=np.float32)

    def render_mesh(
        self,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        return self._vertices, self._normals, self._colors, self._triangles

    def _head_rotation(self) -> np.ndarray:
        cy, sy = math.cos(self._yaw), math.sin(self._yaw)
        cp, sp = math.cos(self._pitch), math.sin(self._pitch)
        return np.array(
            [
                [cy, 0.0, sy],
                [sp * sy, cp, -sp * cy],
                [-cp * sy, sp, cp * cy],
            ],
            dtype=np.float32,
        )

    def mouth_center(self) -> np.ndarray:
        center = np.array(
            (self._mouth_x, self._mouth_y - self._mouth * 0.045, _MOUTH_Z),
            dtype=np.float32,
        )
        return center @ self._head_rotation().T

    def pose_mesh(self) -> tuple[np.ndarray, np.ndarray]:
        vertices = self._vertices.copy()
        normals = self._normals.copy()

        if abs(self._wide) > 0.01 and self._mouth > 0.01:
            mouth_distance = vertices[:, 1] - _MOUTH_Y
            lip_weight = np.exp(-((mouth_distance / 0.075) ** 2))
            lip_weight *= np.exp(
                -((vertices[:, 0] / (_MOUTH_WIDTH * 0.60)) ** 4)
            )
            corner = np.clip(
                np.abs(vertices[:, 0]) / (_MOUTH_WIDTH * 0.48), 0.0, 1.0
            )
            vertices[:, 0] += (
                np.sign(vertices[:, 0]) * self._wide * self._mouth *
                0.040 * corner * lip_weight
            )
            vertices[:, 1] += (
                mouth_distance * self._wide * self._mouth * 0.18 * lip_weight
            )
            vertices[:, 2] += (
                max(0.0, -self._wide) * self._mouth * 0.014 * lip_weight
            )

        if self._mouth > 0.004:
            angle = self._jaw_weights * (self._mouth * _JAW_ANGLE)
            ca, sa = np.cos(angle), np.sin(angle)
            dy = vertices[:, 1] - _JAW_PIVOT[1]
            dz = vertices[:, 2] - _JAW_PIVOT[2]
            vertices[:, 1] = _JAW_PIVOT[1] + dy * ca - dz * sa
            vertices[:, 2] = _JAW_PIVOT[2] + dy * sa + dz * ca
            ny, nz = normals[:, 1].copy(), normals[:, 2].copy()
            normals[:, 1] = ny * ca - nz * sa
            normals[:, 2] = ny * sa + nz * ca

        rotation = self._head_rotation()
        return (np.ascontiguousarray(vertices @ rotation.T),
                np.ascontiguousarray(normals @ rotation.T))
