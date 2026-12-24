"""Проверка обложек из assets/images/covers. Запись только с --apply."""
import csv
import re
import shutil
import sys
from pathlib import Path

from PySide6.QtGui import QImageReader
from sqlalchemy import select

from config import APP_DIR, DEMO_MODE, IMAGES_DIR
from db.database import get_session
from db.models import Product
from services.photos import photos


def main():
    apply = "--apply" in sys.argv
    folder = IMAGES_DIR / "covers"
    bundled = APP_DIR / "dist/SmartPrice/_internal/assets/images/covers"
    seen = set()
    with (APP_DIR / "photos-needed.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter=";"))
    with get_session() as session:
        products = {p.name: p for p in session.scalars(select(Product))}
        count = missing = 0
        for row in rows:
            name = row["Товар"]
            product = products.get(name)
            if not product or product.image_path or photos(name):
                continue
            filename = row["Файл обложки"]
            if not re.fullmatch(r"[\w-]+\.jpg", filename) or filename.casefold() in seen:
                raise ValueError(f"Проверьте имя файла в CSV — {filename}")
            seen.add(filename.casefold())
            files = [folder / (Path(filename).stem + ext) for ext in (".jpg", ".jpeg", ".png", ".webp")]
            files = [f for f in files if f.is_file() and f.resolve().parent == folder.resolve()]
            if not files:
                missing += 1
                continue
            if len(files) != 1 or QImageReader(str(files[0])).read().isNull():
                print("Нужен один исправный файл для", name)
                continue
            source = files[0]
            target = bundled / source.name
            if target.exists() and source.read_bytes() != target.read_bytes():
                print("В сборке уже есть другой файл", source.name)
                continue
            if apply:
                if (APP_DIR / "dist/SmartPrice/SmartPrice.exe").is_file() and not target.exists():
                    bundled.mkdir(parents=True, exist_ok=True)
                    with source.open("rb") as src, target.open("xb") as dst:
                        shutil.copyfileobj(src, dst)
                product.image_path = "covers/" + source.name
            count += 1
            print(name, "→", source.name)
    print("Демо" if DEMO_MODE else "Основная база", "·", "Привязано" if apply else "Готово к привязке",
          count, "· Нет файлов", missing)


if __name__ == "__main__":
    main()
