"""Exercise the same container metadata and PCM layouts as reForge."""
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import av
import numpy as np

from scripts.iib.db.update_image_data import get_exif_data
from scripts.iib.reforge_media import read_media_infotext
from scripts.iib.tool import get_sd_webui_conf, get_valid_img_dirs


INFO = ("Luz del sur, noche\nNegative prompt: blur\n"
        "Steps: 12, Sampler: Euler, CFG scale: 4, Seed: 0, Model: test, Frames: 24, FPS: 24")


def write_sample(path, fmt, text):
    with av.open(str(path), "w", format="matroska" if fmt == "mkv" else fmt) as container:
        container.metadata["comment"] = text
        if fmt in ("mp4", "mkv"):
            stream = container.add_stream("mpeg4", rate=24)
            stream.width = stream.height = 16
            stream.pix_fmt = "yuv420p"
            frame = av.VideoFrame.from_ndarray(np.zeros((16, 16, 3), dtype=np.uint8), format="rgb24")
        else:
            codec = {"flac": "flac", "wav": "pcm_s16le", "mp3": "libmp3lame"}[fmt]
            if codec not in av.codec.codecs_available:
                raise unittest.SkipTest(f"{codec} encoder unavailable")
            stream = container.add_stream(codec, rate=44100, layout="mono")
            frame = av.AudioFrame.from_ndarray(np.zeros((1, 2048), dtype=np.int16), format="s16", layout="mono")
            frame.sample_rate = 44100
        container.mux(stream.encode(frame))
        container.mux(stream.encode(None))


class ReforgeMediaTest(unittest.TestCase):
    def _check_generation_text_roundtrip(self, fmt):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / ("sample." + fmt.upper())
            write_sample(path, fmt, INFO)
            info = get_exif_data(str(path))
            self.assertEqual(info.raw_info, INFO)
            self.assertEqual(info.params.meta["Seed"], "0")
            self.assertEqual(info.params.meta["Sampler"], "Euler")

    def test_generation_text_roundtrip_mp4(self):
        self._check_generation_text_roundtrip("mp4")

    def test_generation_text_roundtrip_mkv(self):
        self._check_generation_text_roundtrip("mkv")

    def test_generation_text_roundtrip_flac(self):
        self._check_generation_text_roundtrip("flac")

    def test_generation_text_roundtrip_wav(self):
        self._check_generation_text_roundtrip("wav")

    def test_generation_text_roundtrip_mp3(self):
        self._check_generation_text_roundtrip("mp3")

    def test_incomplete_media_and_sidecars(self):
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            for suffix in (".mp4", ".mkv", ".flac"):
                path = tmp_path / ("sample" + suffix)
                path.write_bytes(b"incomplete")
                self.assertEqual(read_media_infotext(path), "")
                path.with_suffix(".txt").write_text(INFO, encoding="utf-8")
                self.assertEqual(get_exif_data(str(path)).raw_info, INFO)

    def test_ordinary_media_comments_are_not_prompts(self):
        with tempfile.TemporaryDirectory() as td:
            media = Path(td) / "song.wav"
            write_sample(media, "wav", "A regular audio track")
            self.assertEqual(get_exif_data(str(media)).raw_info, "")

    def test_output_defaults_do_not_mutate_webui_options(self):
        with tempfile.TemporaryDirectory() as td:
            opts = SimpleNamespace(
                data={"outdir_audio_samples": ""},
                outdir_video_samples=td,
                outdir_audio_samples="do-not-use",
            )
            with patch.dict(sys.modules, {"modules.shared": SimpleNamespace(opts=opts)}):
                settings = get_sd_webui_conf()
            self.assertEqual(settings["outdir_audio_samples"], "")
            self.assertEqual(get_valid_img_dirs(settings), [td])
            self.assertEqual(opts.data, {"outdir_audio_samples": ""})

    def test_single_frame_video_cover(self):
        for fmt in ("mp4", "mkv"):
            with self.subTest(fmt=fmt):
                self._check_single_frame_video_cover(fmt)

    def _check_single_frame_video_cover(self, fmt):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from scripts.iib import api

        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            path = tmp_path / f"one-frame.{fmt}"
            write_sample(path, fmt, INFO)
            with (
                patch.object(api, "get_cache_dir", lambda: str(tmp_path)),
                patch.object(api.DataBase, "path", str(tmp_path / "iib.db")),
                patch.object(api, "mem", dict(api.mem)),
                patch.dict(os.environ, {"IIB_ACCESS_CONTROL_ALLOWED_PATHS": str(tmp_path)}),
            ):
                app = FastAPI()
                api.infinite_image_browsing_api(app)
                with TestClient(app) as client:
                    result = client.get("/infinite_image_browsing/video_cover", params={"path": str(path), "mt": "1"})
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.content[8:12], b"WEBP")


if __name__ == "__main__":
    unittest.main()
