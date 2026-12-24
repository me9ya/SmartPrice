"""Подбор, пользовательские списки и события без дополнительных окон."""
from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QLineEdit,
    QPushButton, QStackedWidget, QSpinBox, QListWidget, QListWidgetItem, QCheckBox, QGridLayout)

from db.seed import CATEGORY_META
from services.catalog_service import format_price
from services.shopping import TASKS, brand, choose, recommend, bundle, suitability, savings_stats, price_events
from services.user_service import UserService
from ui.widgets.product_card import render_product_pixmap
from ui.i18n import localized


class Discovery(QWidget):
    open_product = Signal(int)
    read = Signal()
    navigate = Signal(str)
    changed = Signal()

    def __init__(self):
        super().__init__()
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(12)
        title = QLabel("Подбор и сохранённые товары")
        title.setProperty("h1", True)
        root.addWidget(title)
        nav = QHBoxLayout()
        self.nav = []
        self.stack = QStackedWidget()
        panels = []
        for index, name in enumerate(("Подбор", "Комплект", "Для вас", "История", "Списки", "События", "Экономия")):
            btn = QPushButton(name)
            btn.setCheckable(True)
            btn.setProperty("chip", True)
            btn.clicked.connect(lambda _, i=index: self.select(i))
            nav.addWidget(btn)
            self.nav.append(btn)
            container = QWidget()
            self.stack.addWidget(container)
            layout = QVBoxLayout(container)
            layout.setContentsMargins(0, 0, 0, 0)
            panels.append(layout)
        root.addLayout(nav)
        root.addWidget(self.stack)
        self.stack.setMaximumHeight(195)
        self.category = QComboBox()
        self.task = QComboBox()
        self.task.addItems(TASKS)
        self.priority = QComboBox()
        self.priority.addItems(["Соответствие задаче", "Минимальная цена", "Рейтинг покупателей"])
        self.maker = QComboBox()
        self.budget = self.money()
        self.steps = QStackedWidget()
        panels[0].addWidget(self.steps)
        for label, control in [("1 / 4   Что выбираем?", self.category), ("2 / 4   Какой бюджет, ₸?", self.budget),
                               ("3 / 4   Для каких задач?", self.task), ("4 / 4   Что важнее?", self.priority)]:
            page = QWidget()
            row = QHBoxLayout(page)
            row.addWidget(QLabel(label))
            row.addWidget(control, 1)
            self.steps.addWidget(page)
        self.steps.widget(0).layout().addWidget(self.maker, 1)
        row = QHBoxLayout()
        self.prev = QPushButton("Назад")
        self.next = QPushButton("Далее")
        self.next.setProperty("primary", True)
        self.prev.clicked.connect(lambda: self.step(self.steps.currentIndex()-1))
        self.next.clicked.connect(lambda: self.step(self.steps.currentIndex()+1))
        row.addWidget(self.prev)
        row.addWidget(self.next)
        panels[0].addLayout(row)
        self.category.currentIndexChanged.connect(self.brands)
        self.bundle_budget = self.money()
        self.bundle_task = QComboBox()
        self.bundle_task.addItems(TASKS)
        self.checks = {}
        grid = QGridLayout()
        panels[1].addLayout(grid)
        for i, (key, meta) in enumerate(CATEGORY_META.items()):
            if key == "other":
                continue
            box = QCheckBox(meta["label"].replace("Носимые устройства", "Часы"))
            box.setChecked(key in ("laptops", "audio", "mice"))
            self.checks[key] = box
            grid.addWidget(box, i//4, i%4)
        row = QHBoxLayout()
        row.addWidget(QLabel("Бюджет, ₸"))
        row.addWidget(self.bundle_budget)
        row.addWidget(self.bundle_task)
        row.addWidget(self.action("Собрать комплект", self.refresh))
        panels[1].addLayout(row)
        panels[2].addWidget(QLabel("Учитываем категории и бренды из избранного и последних просмотров."))
        panels[3].addWidget(self.action("Очистить историю просмотров", self.clear_recent))
        self.collection = QComboBox()
        self.collection._user_content = True
        self.collection.currentIndexChanged.connect(self.refresh)
        self.name = QLineEdit()
        self.name.setMaxLength(48)
        self.name.setPlaceholderText("Название списка")
        row = QHBoxLayout()
        row.addWidget(self.collection, 1)
        row.addWidget(self.name, 1)
        row.addWidget(self.action("Создать", self.create_list))
        row.addWidget(self.action("Удалить пустой", self.delete_list))
        panels[4].addLayout(row)
        self.pick = QComboBox()
        self.pick._user_content = True
        self.pick.setMaximumWidth(360)
        row = QHBoxLayout()
        row.addWidget(self.pick, 1)
        row.addWidget(self.action("Добавить", self.add_item))
        row.addWidget(self.action("Убрать выбранный", self.remove_item))
        panels[4].addLayout(row)
        row = QHBoxLayout()
        row.addWidget(self.action("Отметить прочитанными", self.mark))
        row.addWidget(self.action("Мой кабинет", lambda: self.navigate.emit("cabinet")))
        panels[5].addLayout(row)
        note = QLabel("Разница с максимальной доступной ценой при заказе за текущий год. Учитываются позиции с двумя и более предложениями и сохранённой ценой сравнения.")
        note.setWordWrap(True)
        panels[6].addWidget(note)
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.setProperty("muted", True)
        root.addWidget(self.message)
        self.empty = QPushButton("Открыть каталог →")
        self.empty.setProperty("ghost", True)
        self.empty.clicked.connect(lambda: self.navigate.emit("catalog"))
        self.empty.hide()
        root.addWidget(self.empty)
        self.results = QListWidget()
        self.results.setIconSize(QSize(82, 56))
        self.results.setSpacing(3)
        self.results.setWordWrap(True)
        self.results.itemActivated.connect(self.open_item)
        root.addWidget(self.results, 1)
        self.open_btn = self.action("Открыть выбранное", lambda: self.open_item(self.results.currentItem()))
        self.open_btn.setProperty("primary", True)
        root.addWidget(self.open_btn)
        for combo in (self.maker, self.task, self.priority):
            combo.currentIndexChanged.connect(self.live_preview)
        self.budget.editingFinished.connect(self.live_preview)

    def live_preview(self):
        if self.isVisible() and self.stack.currentIndex() == 0 and self.maker.count():
            self.refresh()

    @staticmethod
    def action(label, fn):
        button = QPushButton(label)
        button.clicked.connect(lambda: fn())
        return button

    @staticmethod
    def money():
        spin = QSpinBox()
        spin.setRange(1, 50_000_000)
        spin.setSingleStep(25000)
        spin.setGroupSeparatorShown(True)
        spin.setValue(500000)
        return spin

    def set_data(self, products, profile, favorites):
        self.products, self.profile, self.favorites = products, profile, favorites
        self.by_id = {p.id:p for p in products}
        current = self.category.currentData()
        self.category.blockSignals(True)
        self.category.clear()
        for key, meta in CATEGORY_META.items():
            if any(p.category_key == key for p in products):
                self.category.addItem(meta["label"], key)
        self.category.setCurrentIndex(max(0, self.category.findData(current)))
        self.category.blockSignals(False)
        self.brands()
        self.pick.clear()
        for p in sorted(products, key=lambda x:x.name):
            self.pick.addItem(p.name, p.id)
        self.update_lists()
        self.name.clear()

    def brands(self):
        self.maker.blockSignals(True)
        self.maker.clear()
        self.maker.addItem("Любой бренд", "")
        for value in sorted({brand(p) for p in self.products if p.category_key == self.category.currentData()}):
            self.maker.addItem(value, value)
        self.maker.blockSignals(False)
        self.live_preview()

    def select(self, index):
        self.stack.setCurrentIndex(index)
        for i, btn in enumerate(self.nav):
            btn.setChecked(i == index)
        if index == 0:
            self.step(0)
        else:
            self.refresh()

    def step(self, index):
        if index >= 4:
            self.refresh()
            return
        self.steps.setCurrentIndex(max(0, index))
        self.prev.setEnabled(index > 0)
        self.next.setText("Подобрать три модели" if index == 3 else "Далее →")
        self.refresh()
        self.message.setText("Ответьте на четыре вопроса. Подбор работает локально, по характеристикам и ценам.")

    def update_lists(self, name=None):
        previous = name or self.collection.currentText()
        self.collection.blockSignals(True)
        self.collection.clear()
        self.collection.addItems(list(self.profile.lists))
        self.collection.setCurrentText(previous)
        self.collection.blockSignals(False)

    def create_list(self):
        name = self.name.text().strip()
        if not name or name in self.profile.lists:
            self.message.setText("Введите новое название.")
            return
        self.profile.lists[name] = []
        self.name.clear()
        self.update_lists(name)
        self.save()

    def delete_list(self):
        name = self.collection.currentText()
        if name in self.profile.lists and not self.profile.lists[name]:
            del self.profile.lists[name]
            self.update_lists()
            self.save()
        else:
            self.message.setText("Удалить можно только пустой список.")

    def add_item(self):
        items = self.profile.lists.get(self.collection.currentText())
        if items is None:
            self.message.setText("Сначала создайте список.")
        elif self.pick.currentData() and self.pick.currentData() not in items:
            items.append(self.pick.currentData())
            self.save()

    def remove_item(self):
        item = self.results.currentItem()
        if item:
            self.profile.lists[self.collection.currentText()].remove(item.data(Qt.ItemDataRole.UserRole))
            self.save()

    def clear_recent(self):
        self.profile.recent.clear()
        self.save()
        self.changed.emit()

    def save(self):
        self.profile.save()
        self.refresh()

    def mark(self):
        if self.profile.uid:
            UserService.mark_alerts_notified(self.profile.uid)
            self.read.emit()
            self.refresh()

    def open_item(self, item):
        if item:
            pid = item.data(Qt.ItemDataRole.UserRole)
            if pid:
                self.open_product.emit(pid)
            else:
                self.navigate.emit("cabinet")

    def add(self, p, reason=""):
        reason = localized(reason or p.category_label)
        item = QListWidgetItem(QIcon(render_product_pixmap(p, 82, 56)),
                               f"{p.name}    ·    {format_price(p.min_price)}\n{reason or p.category_label}")
        item.setData(Qt.ItemDataRole.UserRole, p.id)
        item.setSizeHint(QSize(100, 78))
        self.results.addItem(item)

    def refresh(self):
        i = self.stack.currentIndex()
        self.results.clear()
        self.message.clear()
        uid = self.profile.uid
        if i == 0:
            task = self.task.currentIndex()
            matches = choose(self.products, self.category.currentData(), self.budget.value(), task,
                             self.priority.currentIndex(), self.maker.currentData())
            for p in matches[:3]:
                self.add(p, suitability(p, task)[1] + "    ·    " + self.priority.currentText())
            self.message.setText("Подходящие модели" if matches else "Нет совпадений. Увеличьте бюджет или смените бренд.")
        elif i == 1:
            keys = [k for k, box in self.checks.items() if box.isChecked()]
            items = bundle(self.products, keys, self.bundle_budget.value(), self.bundle_task.currentIndex())
            total = sum(p.min_price for p in items)
            self.message.setText(f"Итого {format_price(total)}   ·   Остаток {format_price(self.bundle_budget.value()-total)}" if items else
                                 "Выберите категории и проверьте бюджет. Нужен хотя бы один доступный товар в каждой категории.")
            for p in items:
                self.add(p, suitability(p, self.bundle_task.currentIndex())[1])
        elif i in (2, 3, 4):
            if i == 2:
                items = recommend(self.products, self.profile.recent, self.favorites)[:12]
                self.message.setText("Персональная подборка" if self.profile.recent or self.favorites else "Начните с популярных предложений")
            else:
                ids = self.profile.recent if i == 3 else self.profile.lists.get(self.collection.currentText(), [])
                items = [self.by_id[pid] for pid in ids if pid in self.by_id]
                self.message.setText("Последние просмотры" if i == 3 else "Мой список")
            for p in items:
                self.add(p)
            if not items:
                self.message.setText("Откройте товар в каталоге, чтобы увидеть его здесь." if i == 3 else "Здесь пока нет товаров.")
            if not uid:
                self.message.setText(self.message.text() + "   ·   Гостевые данные сохраняются до выхода из приложения.")
        elif not uid:
            self.message.setText("Войдите в аккаунт, чтобы видеть данные покупок и уведомления.")
        elif i == 5:
            for alert in UserService.get_price_alerts(uid):
                p = self.by_id.get(alert.product_id)
                if p:
                    status = ("Прочитано" if alert.notified else "Цель достигнута") if alert.is_triggered else "Отслеживается"
                    self.add(p, f"{status}   ·   Цель {format_price(alert.target_price)}")
            for order in UserService.get_orders(uid):
                self.results.addItem(localized(f"Заказ №{order.id}   ·   {order.status}   ·   {format_price(order.total_amount)}"))
            for day, p, previous in price_events(self.products):
                delta = p.min_price - previous
                self.add(p, f"{day:%d.%m}    ·    {format_price(previous)} → {format_price(p.min_price)}   "
                         + ("↓ " if delta < 0 else "↑ ") + format_price(abs(delta)))
            self.message.setText("Цели, последние заказы и изменения дневных минимумов за месяц" if self.results.count() else "Пока нет событий. Настройте отслеживание в карточке товара.")
        else:
            stats = savings_stats(uid)
            if stats:
                total, count, best, fraction = stats
                self.message.setText("Моя экономия за год")
                self.results.addItems([localized(line) for line in [f"Сэкономлено   ·   {format_price(total)}", f"Заказов   ·   {count}",
                    f"Доля экономии   ·   {fraction:.1%}", f"Лучший заказ   ·   {format_price(best)}"]])
            else:
                self.message.setText("После первого заказа с ценой сравнения здесь появится статистика.")
        self.results.setVisible(bool(self.results.count()))
        self.empty.setVisible(not self.results.count())
        self.results.setCurrentRow(0)
        self.open_btn.setVisible(bool(self.results.count()) and i != 6)

