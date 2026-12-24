"""Отчёт по каталогу и статистике без личных данных покупателей."""
from datetime import date

import xlsxwriter

from services.analytics_service import AnalyticsService
from services.catalog_service import CatalogService


def export_report(path, actor):
    data = AnalyticsService.get_dashboard_analytics(actor=actor)
    products = CatalogService.get_all_products()
    options = {"strings_to_formulas": False, "strings_to_urls": False}
    with xlsxwriter.Workbook(path, options) as book:
        title = book.add_format({"bold": True, "font_size": 14, "font_color": "#194780"})
        head = book.add_format({"bold": True, "bg_color": "#194780", "font_color": "white"})
        money = book.add_format({"num_format": '#,##0 "₸"'})

        def sheet(name, headers, rows, widths, amounts=()):
            tab = book.add_worksheet(name)
            tab.hide_gridlines(2)
            tab.merge_range(0, 0, 0, len(headers)-1, f"{name}   /   {date.today():%d.%m.%Y}", title)
            tab.set_row(0, 32)
            tab.write_row(2, 0, headers, head)
            tab.freeze_panes(3, 1)
            for col, width in enumerate(widths):
                tab.set_column(col, col, width, money if col in amounts else None)
            for i, row in enumerate(rows, 3):
                tab.write_row(i, 0, row)
            if rows:
                tab.autofilter(2, 0, 2+len(rows), len(headers)-1)

        sheet("Каталог", ["Товар", "Категория", "Магазин", "Минимум", "Максимум", "Разница"],
              [(p.name, p.category_label, p.best_store_name, p.min_price, p.max_price, p.savings)
               for p in sorted(products, key=lambda x: -x.savings)], [46, 25, 24, 18, 18, 18], (3, 4, 5))
        sheet("Предложения", ["Товар", "Магазин", "Цена", "Источник или статус", "Ссылка"],
              [(p.name, o.store_name, o.price, o.last_sync_status or "Без проверки", o.product_url)
               for p in products for o in p.offers], [46, 25, 18, 42, 60], (2,))
        sheet("Поиск", ["Популярные запросы", "Число запросов"], data["top_searches"], [50, 22])
        sheet("Магазины", ["Магазин", "Средний балл", "Число оценок"], data["store_ratings"], [32, 20, 20])
