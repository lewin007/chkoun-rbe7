"""Open any camera-like source: webcam index, phone stream URL, video file, or a photo."""
from __future__ import annotations

import os

import cv2

IMAGE_EXT = (".jpg", ".jpeg", ".png", ".bmp", ".webp")


class Source:
    def __init__(self, src: str = "0", width: int = 1280, height: int = 720):
        self.image = None
        self.cap = None
        if str(src).lower().endswith(IMAGE_EXT):
            self.image = cv2.imread(src)
            if self.image is None:
                raise SystemExit(f"cannot open image {src}")
            return
        target = int(src) if str(src).isdigit() else src
        self.cap = cv2.VideoCapture(target)
        if isinstance(target, int):
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        if not self.cap.isOpened():
            hint = ""
            if isinstance(target, int):
                hint = " — try --source 1, or use your phone (see README: 'Phone as camera')"
            elif str(src).startswith("http"):
                hint = " — is the phone on the same Wi-Fi, and the camera app running?"
            elif not os.path.exists(str(src)):
                hint = " — file not found"
            raise SystemExit(f"cannot open camera/source {src!r}{hint}")

    def read(self):
        if self.image is not None:
            return self.image.copy()
        ok, frame = self.cap.read()
        return frame if ok else None

    def release(self):
        if self.cap is not None:
            self.cap.release()
