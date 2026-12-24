import json
from functools import lru_cache
from config import ASSETS_DIR, IMAGES_DIR

SERIES = {
        "airm4": ("MacBook Air 13 M4", "MacBook Air 15 M4"),
        "airm3": ("MacBook Air 13 M3", "MacBook Air 15 M3"),
        "ipadpro": ("iPad Pro 11 M4", "iPad Pro 13 M4"),
        "ipadair": ("iPad Air 11 M2", "iPad Air 13 M2"),
        "watch10": ("Apple Watch Series 10",),
        "iphone16pro": ("iPhone 16 Pro", "iPhone 16 Pro Max"),
        "iphone16": ("iPhone 16", "iPhone 16 Plus"),
        "iphone16e": ("iPhone 16e",),
        "iphone15": ("iPhone 15",),
        "prom4": ("MacBook Pro 14 M4", "MacBook Pro 16 M4"),
        "airm2": ("MacBook Air 13 M2",),
        "ipadmini": ("iPad mini A17 Pro",),
        "watchultra": ("Apple Watch Ultra 2",),
        "iphone15pro": ("iPhone 15 Pro",),
        "iphone14": ("iPhone 14",),
        "iphone13": ("iPhone 13",),
        "airpodspro": ("AirPods Pro 2",),
        "xiaomi-14": ("Xiaomi 14",),
        "xiaomi-14-ultra": ("Xiaomi 14 Ultra",),
        "xiaomi-pad-6": ("Xiaomi Pad 6",),
        "xiaomi-pad-7": ("Xiaomi Pad 7",),
        "redmi-note-13-pro": ("Xiaomi Redmi Note 13 Pro",),
        "poco-x6-pro": ("POCO X6 Pro",),
        "poco-f6": ("POCO F6",),
        "xiaomi-robot-vacuum-s20": ("Xiaomi Robot Vacuum S20",),
        "xiaomi-robot-vacuum-s20-plus": ("Xiaomi Robot Vacuum S20+",),
        "xiaomi-smart-air-purifier-4-pro": ("Xiaomi Smart Air Purifier 4 Pro",),
        "xiaomi-smart-air-purifier-4-compact": ("Xiaomi Smart Air Purifier 4 Compact",),
        "xiaomi-smart-air-purifier-4-lite": ("Xiaomi Smart Air Purifier",),
        "xiaomi-tv-a-pro-55-2025": ('Xiaomi TV A Pro 55"',),
}
KEYS = {name: key for key, names in SERIES.items() for name in names}


@lru_cache(maxsize=1)
def bundled_covers():
    try:
        data = json.loads((IMAGES_DIR / "covers" / "sources.json").read_text(encoding="utf-8-sig"))
        return {name: row["file"] for name, row in data.items()
                if (IMAGES_DIR / row["file"]).is_file()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


@lru_cache(maxsize=1)
def _gallery_index():
    index: dict[str, list] = {}
    gallery = ASSETS_DIR / "gallery"
    if not gallery.is_dir():
        return {}
    for path in sorted(gallery.iterdir()):
        if not path.is_file() or not path.suffix:
            continue
        stem = path.stem
        if len(stem) > 2 and stem[-2] == "-" and stem[-1].isdigit():
            index.setdefault(stem[:-2], []).append(path)
    return {k: tuple(v) for k, v in index.items()}


def photos(name):
    key = KEYS.get(name)
    if not key:
        return ()
    return _gallery_index().get(key, ())


def gallery_paths(p):
    files = list(photos(p.name))
    if p.full_image_path and (not files or p.image_path not in {"iphone16.png", "macbookpro14.jpg", "apple.jpg", "ipad.jpg", "macbookpro16m4.jpg"}):
        files.insert(0, p.full_image_path)
    folder = IMAGES_DIR / str(p.id)
    if folder.is_dir():
        files.extend(sorted(f for f in folder.iterdir() if f.suffix.lower() in (".jpg", ".png", ".webp", ".jpeg")))
    return files


