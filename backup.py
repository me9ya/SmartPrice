"""Локальная резервная копия PostgreSQL в формате pg_dump -Fc."""
import os
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

from sqlalchemy.engine import make_url

from config import APP_DIR, load_config


def backup():
    url = make_url(load_config().database_url)
    folder = APP_DIR / "backups"
    folder.mkdir(exist_ok=True)
    dest = folder / datetime.now().strftime("smartprice-%Y%m%d-%H%M%S-%f.dump")
    binary = Path(shutil.which("pg_dump") or r"C:\Program Files\PostgreSQL\18\bin\pg_dump.exe")
    env = os.environ.copy()
    if url.password:
        env["PGPASSWORD"] = url.password
    subprocess.run([binary, "-w", "-Fc", "-f", dest, "-h", url.host or "localhost",
                    "-p", str(url.port or 5432), "-U", url.username or "postgres", url.database],
                   env=env, check=True)
    subprocess.run([binary.with_name("pg_restore.exe"), "--list", dest],
                   stdout=subprocess.DEVNULL, check=True)
    print(dest)


if __name__ == "__main__":
    backup()
