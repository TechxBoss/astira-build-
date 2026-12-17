"""Photo-derived face mesh and motion state for the HUD's OpenGL renderer."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PyQt6.QtGui import QImage

from core.avatar import HoloAvatar
from core.avatar_mesh import JAW_MAX, JAW_PIVOT, LANDMARKS

_ASSET_DIR = Path(__file__).resolve().parents[1] / "assets" / "avatar"


class PhotoFaceAvatar(HoloAvatar):
    """Keep the existing audio-timed motion and pose the generated face mesh."""

    def __init__(self) -> None:
        super().__init__()
        mesh_path = _ASSET_DIR / "robot_face.npz"
        texture_path = _ASSET_DIR / "robot_face.png"
        with np.load(mesh_path, allow_pickle=False) as data:
            self._photo_verts = np.asarray(data["positions"], dtype=np.float32)
            self._uvs = np.asarray(data["uvs"], dtype=np.float32)
            self._triangles = np.asarray(data["indices"], dtype=np.int32).reshape(-1, 3)
            self._morphs = np.asarray(data["morphs"], dtype=np.float32)
            morph_names = [str(name) for name in data["morph_names"]]

        if self._photo_verts.shape != (478, 3) or self._uvs.shape != (478, 2):
            raise ValueError("The android face mesh has an unexpected vertex layout")
        if self._morphs.shape != (len(morph_names), 478, 3):
            raise ValueError("The android face morph targets have an unexpected layout")

        self._extend_crown()
        self._morph_index = {name: i for i, name in enumerate(morph_names)}
        self._blink_left = self._morphs[self._morph_index["eyeBlinkLeft"]]
        self._blink_right = self._morphs[self._morph_index["eyeBlinkRight"]]
        mouth_y = float(self._photo_verts[LANDMARKS["lips_out"], 1].mean())
        chin_y = float(self._photo_verts[:478, 1].min())
        self._jaw_weights = np.clip(
            (mouth_y - self._photo_verts[:, 1]) / (mouth_y - chin_y),
            0.0, 1.0,
        ) ** 0.8
        self._jaw_weights *= np.clip(
            0.30 + 0.85 * (self._photo_verts[:, 2] / 0.55), 0.0, 1.0
        )
        self._jaw_weights[LANDMARKS["lips_in"][:10]] = 1.0
        self._jaw_weights[LANDMARKS["lips_out"][:10]] = 0.95
        eye_fans = []
        for ring_name, iris_index in (("eye_l", 468), ("eye_r", 473)):
            ring = LANDMARKS[ring_name]
            eye_fans.extend(
                (ring[i], ring[(i + 1) % len(ring)], iris_index)
                for i in range(len(ring))
            )
        self._triangles = np.concatenate(
            (self._triangles, np.asarray(eye_fans, dtype=np.int32)), axis=0
        )

        self._texture = QImage(str(texture_path))
        if self._texture.isNull():
            raise FileNotFoundError(f"Could not load android face texture: {texture_path}")
        self._texture = self._texture.convertToFormat(QImage.Format.Format_RGBA8888)
        self.SPAN = float(np.ptp(self._photo_verts[:, 1]))

        mouth_uv = self._uvs[[61, 13, 291, 14]]
        self._mouth_uv = (float(mouth_uv[:, 0].mean()), float(mouth_uv[:, 1].mean()))
        self._mouth_width_uv = float(abs(self._uvs[61, 0] - self._uvs[291, 0]))

    def _extend_crown(self) -> None:
        edges = np.concatenate(
            (self._triangles[:, [0, 1]], self._triangles[:, [1, 2]],
             self._triangles[:, [2, 0]]),
            axis=0,
        )
        edges.sort(axis=1)
        unique, counts = np.unique(edges, axis=0, return_counts=True)
        boundary = np.unique(unique[counts == 1])
        top = boundary[self._photo_verts[boundary, 1] > 0.55]
        top = top[np.argsort(self._photo_verts[top, 0])]
        if len(top) < 3:
            raise ValueError("The android face mesh has no usable crown boundary")

        base_count = len(self._photo_verts)
        source = self._photo_verts[top]
        source_uv = self._uvs[top]
        taper = np.clip(1.0 - (source[:, 0] / 0.92) ** 2, 0.0, 1.0)
        crown = source.copy()
        crown[:, 0] *= 1.0 - 0.14 * taper
        crown[:, 1] += 0.28 * taper
        crown[:, 2] = source[:, 2] * 0.55 + 0.02 * taper
        crown_uv = source_uv.copy()
        crown_uv[:, 0] = 0.5 + (source_uv[:, 0] - 0.5) * (1.0 - 0.10 * taper)
        crown_uv[:, 1] = np.minimum(0.995, source_uv[:, 1] + 0.08 * taper)

        cap_faces = []
        for i in range(len(top) - 1):
            lower_left, lower_right = int(top[i]), int(top[i + 1])
            upper_left, upper_right = base_count + i, base_count + i + 1
            cap_faces.extend(((lower_left, lower_right, upper_right),
                              (lower_left, upper_right, upper_left)))

        self._photo_verts = np.concatenate((self._photo_verts, crown), axis=0)
        self._uvs = np.concatenate((self._uvs, crown_uv), axis=0)
        self._morphs = np.pad(self._morphs, ((0, 0), (0, len(crown)), (0, 0)))
        self._triangles = np.concatenate(
            (self._triangles, np.asarray(cap_faces, dtype=np.int32)), axis=0
        )

    def render_mesh(self) -> tuple[np.ndarray, np.ndarray, np.ndarray, QImage]:
        return self._photo_verts, self._uvs, self._triangles, self._texture

    def pose_vertices(self) -> np.ndarray:
        vertices = self._photo_verts.copy()

        if self._mouth > 0.004:
            angle = self._jaw_weights * (self._mouth * JAW_MAX)
            ca, sa = np.cos(angle), np.sin(angle)
            dy = vertices[:, 1] - JAW_PIVOT[1]
            dz = vertices[:, 2] - JAW_PIVOT[2]
            vertices[:, 1] = JAW_PIVOT[1] + dy * ca - dz * sa
            vertices[:, 2] = JAW_PIVOT[2] + dy * sa + dz * ca

        blink = max(self._blink, 1.0 - self._lids)
        if blink > 0.01:
            vertices += (self._blink_left + self._blink_right) * blink

        if abs(self._wide) > 0.01 and self._mouth > 0.01:
            mouth = vertices[[61, 13, 291, 14]]
            centre_x = float(mouth[:, 0].mean())
            centre_y = float(mouth[:, 1].mean())
            weight = np.exp(-((vertices[:, 1] - centre_y) / 0.20) ** 2)
            weight *= np.exp(-((vertices[:, 0] - centre_x) / 0.48) ** 2)
            spread = self._wide * self._mouth * 0.035 * weight
            vertices[:, 0] += (vertices[:, 0] - centre_x) * spread
            vertices[:, 2] += spread * 0.035

        cy, sy = math.cos(self._yaw), math.sin(self._yaw)
        cp, sp = math.cos(self._pitch), math.sin(self._pitch)
        rotation = np.array(
            [
                [cy, 0.0, sy],
                [sp * sy, cp, -sp * cy],
                [-cp * sy, sp, cp * cy],
            ],
            dtype=np.float32,
        )
        return np.ascontiguousarray(vertices @ rotation.T)

