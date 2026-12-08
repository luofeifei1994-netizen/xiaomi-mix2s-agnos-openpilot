import os
import shutil
import subprocess


class Camera:
  """Zero-dependency V4L2 USB UVC webcam reader using AGNOS built-in ffmpeg -> raw NV12."""

  def __init__(self, cam_type_state, stream_type, camera_id):
    self.cam_type_state = cam_type_state
    self.stream_type = stream_type
    self.cur_frame_id = 0
    self.dev = f"/dev/video{camera_id}" if str(camera_id).isdigit() else str(camera_id)
    self.W = int(os.getenv("WEBCAM_W", "1280"))
    self.H = int(os.getenv("WEBCAM_H", "720"))
    self.fps = int(os.getenv("WEBCAM_FPS", "20"))
    self.frame_size = self.W * self.H * 3 // 2
    self.proc = None
    print(f"Opening {cam_type_state} at {self.dev} ({self.W}x{self.H}@{self.fps} NV12 via ffmpeg)")

  def read_frames(self):
    ffmpeg = shutil.which("ffmpeg") or "/usr/bin/ffmpeg"
    cmd = [
      ffmpeg, "-hide_banner", "-loglevel", "error",
      "-f", "v4l2", "-video_size", f"{self.W}x{self.H}", "-framerate", str(self.fps),
      "-i", self.dev,
      "-pix_fmt", "nv12", "-f", "rawvideo", "pipe:1",
    ]
    self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, bufsize=self.frame_size * 2)
    try:
      while True:
        buf = self.proc.stdout.read(self.frame_size)
        if not buf or len(buf) != self.frame_size:
          break
        yield buf
    finally:
      if self.proc:
        self.proc.terminate()
        self.proc.wait(timeout=2)
