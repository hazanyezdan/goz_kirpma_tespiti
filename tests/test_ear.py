"""EAR hesabı testleri."""

import math

import numpy as np
import pytest

from blink.config import LEFT_EYE_IDX, RIGHT_EYE_IDX
from blink.ear import ear_both_eyes, eye_aspect_ratio


def make_eye(width: float, height: float) -> np.ndarray:
    """p1..p6 sırasıyla sentetik göz: genişlik `width`, açıklık `height`."""
    w, h = width, height
    return np.array(
        [
            [0, 0],  # p1 köşe
            [w / 3, -h / 2],  # p2 üst
            [2 * w / 3, -h / 2],  # p3 üst
            [w, 0],  # p4 köşe
            [2 * w / 3, h / 2],  # p5 alt (p3'ün karşısı)
            [w / 3, h / 2],  # p6 alt (p2'nin karşısı)
        ],
        dtype=float,
    )


def test_ear_known_value():
    # Dikeyler 10, yatay 30 -> (10+10)/(2*30) = 1/3
    assert eye_aspect_ratio(make_eye(30, 10)) == pytest.approx(1 / 3)


def test_ear_closed_eye_is_zero():
    assert eye_aspect_ratio(make_eye(30, 0)) == pytest.approx(0.0)


def test_ear_scale_invariant():
    # Yüz kameraya yaklaşınca (ölçek x4) EAR değişmemeli.
    assert eye_aspect_ratio(make_eye(30, 10) * 4) == pytest.approx(eye_aspect_ratio(make_eye(30, 10)))


def test_ear_rotation_invariant():
    th = math.radians(25)  # baş eğilmesi
    rot = np.array([[math.cos(th), -math.sin(th)], [math.sin(th), math.cos(th)]])
    eye = make_eye(30, 10)
    assert eye_aspect_ratio(eye @ rot.T) == pytest.approx(eye_aspect_ratio(eye))


def test_ear_degenerate_returns_nan():
    assert math.isnan(eye_aspect_ratio(np.zeros((6, 2))))


def test_ear_wrong_shape_raises():
    with pytest.raises(ValueError):
        eye_aspect_ratio(np.zeros((5, 2)))


def test_ear_both_eyes_average():
    lm = np.zeros((478, 2))
    lm[list(LEFT_EYE_IDX)] = make_eye(30, 10)  # 1/3
    lm[list(RIGHT_EYE_IDX)] = make_eye(30, 6) + 100  # 0.2
    left, right, mean = ear_both_eyes(lm)
    assert left == pytest.approx(1 / 3)
    assert right == pytest.approx(0.2)
    assert mean == pytest.approx((1 / 3 + 0.2) / 2)


def test_eye_indices_are_mediapipe_eye_contours():
    """İndeksler MediaPipe'ın resmi göz konturu listelerinde olmalı."""
    vision = pytest.importorskip("mediapipe.tasks.python.vision")
    C = vision.FaceLandmarksConnections

    def pts(conns):
        return {c.start for c in conns} | {c.end for c in conns}

    assert set(LEFT_EYE_IDX) <= pts(C.FACE_LANDMARKS_LEFT_EYE)
    assert set(RIGHT_EYE_IDX) <= pts(C.FACE_LANDMARKS_RIGHT_EYE)
