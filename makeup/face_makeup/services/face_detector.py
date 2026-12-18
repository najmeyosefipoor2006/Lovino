import logging
import threading
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from django.conf import settings
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

logger = logging.getLogger("face_makeup")

_instance = None
_instance_lock = threading.Lock()


def find_model_path():
    configured = getattr(settings, "FACE_LANDMARKER_MODEL_PATH", None)

    if configured:
        path = Path(configured)
        if path.is_file():
            return path
        raise FileNotFoundError(
            f"Face Landmarker model does not exist: {path}"
        )

    app_dir = Path(__file__).resolve().parent
    base_dir = Path(settings.BASE_DIR)

    candidates = [
        app_dir.parent / "models" / "face_landmarker.task",
        app_dir / "models" / "face_landmarker.task",
        app_dir / "face_landmarker.task",
        base_dir / "models" / "face_landmarker.task",
        base_dir / "face_landmarker.task",
    ]

    for path in candidates:
        if path.is_file():
            return path

    raise FileNotFoundError(
        "Set FACE_LANDMARKER_MODEL_PATH in Django settings "
        "to the existing face_landmarker.task file."
    )


class FaceDetector:
    def __init__(self):
        self._lock = threading.Lock()

        model_path = find_model_path()
        logger.info("Loading Face Landmarker: %s", model_path)

        options = vision.FaceLandmarkerOptions(
            base_options=python.BaseOptions(
                model_asset_path=str(model_path)
            ),
            running_mode=vision.RunningMode.IMAGE,
            num_faces=1,
            min_face_detection_confidence=0.5,
            min_face_presence_confidence=0.5,
            output_face_blendshapes=False,
            output_facial_transformation_matrixes=False,
        )

        self._model = vision.FaceLandmarker.create_from_options(options)

    def detect(self, image_bgr):
        if (
            image_bgr is None
            or image_bgr.ndim != 3
            or image_bgr.shape[2] != 3
        ):
            raise ValueError("Expected a BGR image with three channels.")

        height, width = image_bgr.shape[:2]

        rgb = np.ascontiguousarray(
            cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
        )
        image = mp.Image(
            image_format=mp.ImageFormat.SRGB,
            data=rgb,
        )

        # A shared model must not process simultaneous requests.
        with self._lock:
            result = self._model.detect(image)

        if not result.face_landmarks:
            return None

        return np.asarray(
            [
                (point.x * width, point.y * height)
                for point in result.face_landmarks[0]
            ],
            dtype=np.float32,
        )


def get_face_detector():
    global _instance

    if _instance is None:
        with _instance_lock:
            if _instance is None:
                _instance = FaceDetector()

    return _instance
