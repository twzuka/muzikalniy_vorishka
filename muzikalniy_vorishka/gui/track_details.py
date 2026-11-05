"""Read display information and embedded artwork from a confirmed audio file."""
from pathlib import Path

from muzikalniy_vorishka.audio_report import describe


def track_details(path: Path) -> tuple[str, str, bytes | None]:
    title = path.stem
    artwork = None
    try:
        from mutagen import File

        audio = File(path)
        tags = getattr(audio, "tags", None)
        if tags:
            def text(*keys):
                for key in keys:
                    value = tags.get(key)
                    if value:
                        if isinstance(value, (list, tuple)):
                            value = value[0]
                        return str(value)
                return ""

            artist = text("TPE1", "artist", "\xa9ART")
            name = text("TIT2", "title", "\xa9nam")
            if name:
                title = f"{artist} — {name}" if artist else name
            pictures = getattr(audio, "pictures", [])
            if pictures:
                artwork = pictures[0].data
            elif hasattr(tags, "getall"):
                images = tags.getall("APIC")
                if images:
                    artwork = images[0].data
            elif tags.get("covr"):
                artwork = bytes(tags["covr"][0])
    except Exception:
        pass
    return title, describe(path)[len(path.name) + 3:], artwork
