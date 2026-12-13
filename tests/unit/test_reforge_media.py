"""Exercise the same container metadata and PCM layouts as reForge."""
import sys
from types import SimpleNamespace
from unittest.mock import patch

import av
import numpy as np
import pytest

from scripts.iib.db.update_image_data import get_exif_data
from scripts.iib.reforge_media import read_media_infotext
from scripts.iib.tool import get_sd_webui_conf, get_valid_img_dirs


INFO = ("Luz del sur, noche\nNegative prompt: blur\n"
        "Steps: 12, Sampler: Euler, CFG scale: 4, Seed: 0, Model: test, Frames: 24, FPS: 24")


def write_sample(path, fmt, text):
    with av.open(str(path), "w", format=fmt) as container:
        container.metadata["comment"] = text
        if fmt == "mp4":
            stream = container.add_stream("mpeg4", rate=24)
            stream.width = stream.height = 16
            stream.pix_fmt = "yuv420p"
            frame = av.VideoFrame.from_ndarray(np.zeros((16, 16, 3), dtype=np.uint8), format="rgb24")
        else:
            codec = {"flac": "flac", "wav": "pcm_s16le", "mp3": "libmp3lame"}[fmt]
            if codec not in av.codec.codecs_available:
                pytest.skip(f"{codec} encoder unavailable")
            stream = container.add_stream(codec, rate=44100, layout="mono")
            frame = av.AudioFrame.from_ndarray(np.zeros((1, 2048), dtype=np.int16), format="s16", layout="mono")
            frame.sample_rate = 44100
        container.mux(stream.encode(frame))
        container.mux(stream.encode(None))


@pytest.mark.parametrize("fmt", ["mp4", "flac", "wav", "mp3"])
def test_generation_text_roundtrip(tmp_path, fmt):
    path = tmp_path / ("sample." + fmt.upper())
    write_sample(path, fmt, INFO)
    info = get_exif_data(str(path))
    assert info.raw_info == INFO
    assert info.params.meta["Seed"] == "0"
    assert info.params.meta["Sampler"] == "Euler"


def test_incomplete_media_and_sidecars(tmp_path):
    for suffix in (".mp4", ".flac"):
        path = tmp_path / ("sample" + suffix)
        path.write_bytes(b"incomplete")
        assert read_media_infotext(path) == ""
        path.with_suffix(".txt").write_text(INFO, encoding="utf-8")
        assert get_exif_data(str(path)).raw_info == INFO


def test_ordinary_media_comments_are_not_prompts(tmp_path):
    media = tmp_path / "song.wav"
    write_sample(media, "wav", "A regular audio track")
    assert get_exif_data(str(media)).raw_info == ""


def test_output_defaults_do_not_mutate_webui_options(tmp_path):
    opts = SimpleNamespace(data={"outdir_audio_samples": ""}, outdir_video_samples=str(tmp_path),
                           outdir_audio_samples="do-not-use")
    with patch.dict(sys.modules, {"modules.shared": SimpleNamespace(opts=opts)}):
        settings = get_sd_webui_conf()
    assert settings["outdir_audio_samples"] == ""
    assert get_valid_img_dirs(settings) == [str(tmp_path)]
    assert opts.data == {"outdir_audio_samples": ""}


def test_single_frame_video_cover(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from scripts.iib import api

    path = tmp_path / "one-frame.mp4"
    write_sample(path, "mp4", INFO)
    monkeypatch.setattr(api, "get_cache_dir", lambda: str(tmp_path))
    monkeypatch.setattr(api.DataBase, "path", str(tmp_path / "iib.db"))
    monkeypatch.setattr(api, "mem", dict(api.mem))
    monkeypatch.setenv("IIB_ACCESS_CONTROL_ALLOWED_PATHS", str(tmp_path))
    app = FastAPI()
    api.infinite_image_browsing_api(app)
    with TestClient(app) as client:
        result = client.get("/infinite_image_browsing/video_cover", params={"path": str(path), "mt": "1"})
    assert result.status_code == 200
    assert result.content[8:12] == b"WEBP"
