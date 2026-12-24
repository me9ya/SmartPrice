"""Точка входа desktop-приложения SmartPrice (PySide6 + PostgreSQL + AI)."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from config import APP_DIR, DEMO_MODE, load_config
from db.database import init_db
from db.seed import seed_database
from ui.main_window import MainWindow
from ui.theme import build_stylesheet
from ui.widgets.auth_dialog import AuthDialog


def main() -> int:
    if "--check" in sys.argv and DEMO_MODE:
        import os
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = QApplication(sys.argv)
    app.setApplicationName("SmartPrice")

    cfg = load_config()
    theme = cfg.app_theme if cfg.app_theme in ("dark", "light") else "dark"
    app.setProperty("sp_theme", theme)
    app.setStyleSheet(build_stylesheet(theme))

    try:
        init_db(cfg.database_url)
        seeded = seed_database(force=False)
        if DEMO_MODE and seeded["products"] and not seeded.get("upgrade"):
            from scrapers.feed_importer import import_feed_file
            import_feed_file(APP_DIR / "demo/01_start.csv")
            import_feed_file(APP_DIR / "demo/03_technodom.csv")
    except Exception as exc:
        if "--check" in sys.argv:
            return 1
        QMessageBox.critical(
            None,
            "Ошибка подключения к PostgreSQL",
            "Не удалось подключиться к базе данных PostgreSQL.\n\n"
            f"Тип ошибки: {type(exc).__name__}\n\n"
            "Проверьте, что служба PostgreSQL запущена и параметры в файле .env указаны верно.",
        )
        return 1

    if "--check" in sys.argv and DEMO_MODE:
        from services.report import export_report
        window = MainWindow()
        return 0 if window.products and callable(export_report) else 2

    # Окно входа и регистрации при запуске приложения
    auth_dlg = AuthDialog(theme=theme, initial_tab="login", allow_guest=True)
    if auth_dlg.exec() != QDialog.DialogCode.Accepted:
        return 0

    window = MainWindow(initial_user=auth_dlg.authenticated_user)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
