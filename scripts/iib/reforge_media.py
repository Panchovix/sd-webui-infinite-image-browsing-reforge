"""Extract the generation comment written by reForge without decoding media."""

from pathlib import Path

# Only the containers exported by modules_forge.media. Use a local file handle
# and a specific demuxer so an arbitrary playlist is never opened by URL.
_FORMATS = {".mp4": "mov", ".mkv": "matroska", ".flac": "flac", ".wav": "wav", ".mp3": "mp3"}


def read_media_infotext(path):
    fmt = _FORMATS.get(Path(path).suffix.lower())
    if not fmt:
        return ""
    import av

    try:
        with open(path, "rb") as stream, av.open(stream, mode="r", format=fmt) as container:
            for key, value in container.metadata.items():
                if key.lower() == "comment" and "Steps:" in value:
                    return value.strip()
    except (OSError, ValueError, av.error.FFmpegError):
        # Missing, partially written or unsupported media can still have a sidecar.
        pass
    return ""
