"""Начальное заполнение PostgreSQL каталогом товаров, магазинами, историей цен и демо-данными."""

from __future__ import annotations

import random
from datetime import timedelta

import bcrypt
from sqlalchemy import func, select

from config import DEMO_MODE
from db.catalog_data import ADDITIONS, ACCESSORIES
from db.database import get_session
from db.models import (
    CatalogUpdate,
    Price,
    PriceHistory,
    Product,
    Review,
    SearchHistory,
    Store,
    StoreRating,
    User,
    utcnow,
)

CATEGORY_META: dict[str, dict[str, str]] = {
    "smartphones": {"label": "Смартфоны", "icon": "📱", "color": "#0d9488"},
    "laptops": {"label": "Ноутбуки", "icon": "💻", "color": "#2563eb"},
    "tablets": {"label": "Планшеты", "icon": "📲", "color": "#d97706"},
    "tv": {"label": "Телевизоры", "icon": "📺", "color": "#ea580c"},
    "audio": {"label": "Аудио", "icon": "🎧", "color": "#e11d48"},
    "wearables": {"label": "Носимые устройства", "icon": "⌚", "color": "#7c3aed"},
    "gaming": {"label": "Игры и консоли", "icon": "🎮", "color": "#65a30d"},
    "camera": {"label": "Фото и видео", "icon": "📷", "color": "#db2777"},
    "monitors": {"label": "Мониторы", "icon": "🖥️", "color": "#0284c7"},
    "home": {"label": "Умный дом", "icon": "🏠", "color": "#16a34a"},
    "mice": {"label": "Мыши", "icon": "🖱", "color": "#465499"},
    "other": {"label": "Другое", "icon": "📦", "color": "#64748b"},
}

SEED_STORES: list[tuple[str, str]] = [
    ("Sulpak", "https://www.sulpak.kz"),
    ("Technodom", "https://www.technodom.kz"),
    ("Mechta", "https://www.mechta.kz"),
    ("Kaspi Магазин", "https://kaspi.kz/shop"),
    ("DNS", "https://www.dns-shop.kz"),
    ("Alser", "https://alser.kz"),
    ("iSpace", "https://ispace.kz"),
    ("Shop.kz", "https://shop.kz"),
    ("Evrika", "https://evrika.com"),
    ("Samsung Store", "https://samsung.com/kz"),
]

# (name, category_key, icon, base_price, image_filename, description)
SEED_PRODUCTS: list[tuple[str, str, str, int, str, str]] = [
    # Смартфоны
    ("iPhone 16 Pro Max", "smartphones", "📱", 685000, "iphone16.png", "Флагманский смартфон Apple с чипом A18 Pro, титановым корпусом и камерой 48 МП."),
    ("iPhone 16 Pro", "smartphones", "📱", 580000, "iphone16.png", "Компактный флагман Apple с экраном 120 Гц ProMotion и 5x оптическим зумом."),
    ("iPhone 16", "smartphones", "📱", 455000, "apple.jpg", "Сбалансированный смартфон Apple с чипом A18 и кнопкой управления камерой."),
    ("Samsung Galaxy S25 Ultra", "smartphones", "📱", 715000, "samsung.jpg", "Топовый Android-смартфон со стилусом S Pen, экраном 6.9\" AMOLED и камерой 200 МП."),
    ("Samsung Galaxy S25", "smartphones", "📱", 455000, "samsung.jpg", "Мощный компактный флагман Samsung с ярким Dynamic AMOLED 2X дисплеем."),
    ("Samsung Galaxy A55", "smartphones", "📱", 210000, "samsung.jpg", "Надёжный смартфон среднего класса с защитой IP67 и экраном 120 Гц."),
    ("Xiaomi 14 Ultra", "smartphones", "📱", 425000, "", "Камерофон с оптикой Leica и быстрой зарядкой 90 Вт."),
    ("Xiaomi 14", "smartphones", "📱", 280000, "", "Компактный флагман Xiaomi на Snapdragon 8 Gen 3 с OLED-экраном."),
    ("Xiaomi Redmi Note 13 Pro", "smartphones", "📱", 132000, "", "Популярный смартфон с камерой 200 МП и AMOLED-экраном 120 Гц."),
    ("Google Pixel 9 Pro", "smartphones", "📱", 510000, "", "Смартфон Google с передовыми ИИ-функциями и эталонной мобильной фотографией."),
    ("POCO X6 Pro", "smartphones", "📱", 175000, "", "Высокопроизводительный смартфон для игр с отличным соотношением цены и мощности."),
    ("OnePlus 12", "smartphones", "📱", 350000, "", "Быстрый флагман с зарядкой 100 Вт и камерой Hasselblad."),
    # Ноутбуки
    ("MacBook Pro 16 M4", "laptops", "💻", 1210000, "macbookpro16m4.jpg", "Профессиональный ноутбук Apple с экраном Liquid Retina XDR и автономностью до 22 ч."),
    ("MacBook Pro 14 M4", "laptops", "💻", 980000, "macbookpro14.jpg", "Компактная рабочая станция на чипе Apple M4 для разработки, видео и дизайна."),
    ("MacBook Air 13 M3", "laptops", "💻", 560000, "macbookpro14.jpg", "Ультралёгкий бесшумный ноутбук для учёбы, офиса и путешествий."),
    ("ASUS ROG Zephyrus G14", "laptops", "💻", 650000, "", "Игровой ультрабук с OLED-дисплеем и дискретной видеокартой RTX."),
    ("ASUS ZenBook 14 OLED", "laptops", "💻", 320000, "", "Тонкий металлический ноутбук с контрастным OLED-экраном."),
    ("Lenovo Legion Pro 5", "laptops", "💻", 560000, "leonvo.jpg", "Мощный игровой ноутбук с эффективной системой охлаждения и экраном 240 Гц."),
    ("Lenovo IdeaPad Slim 5", "laptops", "💻", 220000, "leonvo.jpg", "Практичный ноутбук на каждый день для учёбы, браузера и офисных программ."),
    ("MSI Titan GT77", "laptops", "💻", 990000, "msititan.jpg", "Максимально мощный игровой ноутбук-флагман с механической клавиатурой."),
    ("Razer Blade 15", "laptops", "💻", 880000, "razer.jpg", "Премиальный игровой ноутбук в тонком алюминиевом корпусе."),
    ("HP Pavilion 15", "laptops", "💻", 215000, "", "Универсальный ноутбук с большим экраном и удобной клавиатурой."),
    # Планшеты
    ("iPad Pro 13 M4", "tablets", "📲", 850000, "ipad.jpg", "Ультратонкий планшет с Tandem OLED дисплеем и процессором M4."),
    ("iPad Air 11 M2", "tablets", "📲", 390000, "ipad.jpg", "Универсальный планшет Apple для заметок, рисования и развлечений."),
    ("Samsung Galaxy Tab S9 Ultra", "tablets", "📲", 680000, "", "Огромный 14.6\" AMOLED-планшет со стилусом S Pen в комплекте."),
    ("Samsung Galaxy Tab S9 FE", "tablets", "📲", 220000, "", "Защищённый планшет с экраном 90 Гц и поддержкой S Pen."),
    ("Xiaomi Pad 6", "tablets", "📲", 190000, "", "Доступный производительный планшет с экраном 144 Гц и металлическим корпусом."),
    # Телевизоры
    ("LG OLED C4 55\"", "tv", "📺", 455000, "lgoled.jpeg", "Эталонный OLED-телевизор с бесконечным контрастом, 120 Гц и HDMI 2.1."),
    ("LG OLED C4 65\"", "tv", "📺", 650000, "lgoled.jpeg", "Большой 65-дюймовый OLED-экран для домашнего кинотеатра и консолей."),
    ("Samsung QLED 65\" 4K", "tv", "📺", 480000, "samsungtv.jpg", "Яркий 4K QLED-телевизор с квантовыми точками и Smart TV Tizen."),
    ("Samsung Frame TV 55\"", "tv", "📺", 395000, "samsungtv.jpg", "Дизайнерский телевизор с матовым экраном в стиле картины."),
    ("Xiaomi TV A Pro 55\"", "tv", "📺", 180000, "", "Доступный 4K Google TV с тонкими металлическими рамками."),
    ("TCL 55\" QLED", "tv", "📺", 168000, "", "Выгодный QLED-телевизор с поддержкой Dolby Vision и HDR10+."),
    # Аудио
    ("AirPods Pro 2", "audio", "🎧", 129000, "", "Беспроводные наушники Apple с активным шумоподавлением и кейсом USB-C."),
    ("Sony WH-1000XM5", "audio", "🎧", 164000, "", "Флагманские полноразмерные наушники с лучшим шумоподавлением и 30 ч работы."),
    ("Samsung Galaxy Buds3 Pro", "audio", "🎧", 95000, "", "Hi-Fi TWS-наушники с адаптивным шумоподавлением."),
    ("Marshall Major V", "audio", "🎧", 65000, "", "Культовые накладные наушники с фирменным звуком и 100 часами автономности."),
    ("JBL Charge 5", "audio", "🔊", 55000, "", "Мощная водонепроницаемая портативная колонка со встроенным пауэрбанком."),
    ("Sennheiser Momentum 4", "audio", "🎧", 155000, "", "Аудиофильские беспроводные наушники с 60 часами автономной работы."),
    # Носимые устройства
    ("Apple Watch Series 10", "wearables", "⌚", 220000, "", "Смарт-часы Apple с увеличенным широкоугольным OLED-экраном и быстрой зарядкой."),
    ("Apple Watch Ultra 2", "wearables", "⌚", 420000, "", "Экстремальные смарт-часы в титановом корпусе с двухчастотным GPS."),
    ("Samsung Galaxy Watch 7", "wearables", "⌚", 135000, "", "Умные часы на Wear OS с продвинутым мониторингом здоровья и сна."),
    ("Garmin Fenix 8", "wearables", "⌚", 480000, "", "Профессиональные мультиспортивные часы с картами и огромной автономностью."),
    ("Huawei Watch GT 5 Pro", "wearables", "⌚", 115000, "", "Элегантные часы из титана и сапфира с работой до 14 дней."),
    # Игры и консоли
    ("PlayStation 5 Slim", "gaming", "🎮", 242000, "", "Компактная версия игровой консоли Sony с SSD 1 ТБ и геймпадом DualSense."),
    ("Xbox Series X", "gaming", "🎮", 270000, "", "Мощная консоль Microsoft для игр в 4K и подписки Game Pass."),
    ("Nintendo Switch OLED", "gaming", "🎮", 170000, "", "Гибридная портативная консоль с ярким 7-дюймовым OLED-экраном."),
    ("Steam Deck OLED", "gaming", "🎮", 290000, "", "Портативный игровой ПК от Valve с OLED-экраном 90 Гц."),
    ("Meta Quest 3", "gaming", "🎮", 196000, "", "Автономный VR/MR-шлем нового поколения с цветной смешанной реальностью."),
    ("ASUS ROG Ally", "gaming", "🎮", 320000, "", "Портативная игровая консоль на Windows с процессором Ryzen Z1 Extreme."),
    # Фото и видео
    ("Sony Alpha A7 IV", "camera", "📷", 980000, "sonyalpha.jpg", "Полнокадровая беззеркальная камера 33 МП для фото и 4K 60p видео."),
    ("Nikon Z6 III", "camera", "📷", 890000, "nikon.jpg", "Скоростная полнокадровая камера Nikon с частично слоистой матрицей."),
    ("Canon EOS R8", "camera", "📷", 560000, "", "Лёгкая полнокадровая беззеркальная камера с быстрым автофокусом."),
    ("DJI Mini 4 Pro (дрон)", "camera", "📷", 322000, "", "Компактный дрон весом до 249 г со съёмкой 4K HDR и всенаправленными датчиками."),
    ("GoPro Hero 13", "camera", "📷", 180000, "", "Экшн-камера с улучшенной стабилизацией HyperSmooth и сменными объективами."),
    # Мониторы
    ("Samsung Odyssey G9 49\"", "monitors", "🖥️", 585000, "", "Сверхширокий изогнутый игровой монитор 49\" Dual QHD 240 Гц."),
    ("LG UltraGear 27\" 4K", "monitors", "🖥️", 192000, "", "Игровой 4K IPS-монитор 144 Гц с быстрым откликом 1 мс."),
    ("Dell UltraSharp 27\" 4K", "monitors", "🖥️", 198000, "", "Профессиональный монитор с точной цветопередачей и USB-C хабом."),
    ("AOC 27\" 165Hz", "monitors", "🖥️", 92000, "", "Доступный игровой монитор 27 дюймов с плавной развёрткой 165 Гц."),
    # Умный дом
    ("Xiaomi Robot Vacuum S20+", "home", "🏠", 182000, "", "Робот-пылесос с лидаром, сухой и влажной уборкой с вращающимися мопами."),
    ("Roborock S8 Pro Ultra", "home", "🏠", 355000, "", "Флагманский робот-пылесос со станцией полного самообслуживания."),
    ("Xiaomi Smart Air Purifier", "home", "🏠", 62000, "", "Умный очиститель воздуха с HEPA-фильтром и управлением со смартфона."),
    ("TP-Link Deco XE75 WiFi 6", "home", "🏠", 86000, "", "Mesh-система Wi-Fi 6E для стабильного покрытия большой квартиры или дома."),
]

ORIGINAL_NAMES = frozenset(row[0] for row in SEED_PRODUCTS)
SEED_PRODUCTS.extend(ADDITIONS)
STORE_VARIATIONS = [-0.04, -0.02, 0.0, 0.015, 0.03, -0.03, 0.045, -0.01, 0.06, 0.025]


def infer_category_key(name: str) -> str:
    value = name.lower()
    if "мышь" in value or value.startswith(("logitech g102", "logitech g305", "logitech mx master")):
        return "mice"
    if any(k in value for k in ("iphone", "galaxy s", "galaxy a", "xiaomi 14", "redmi", "poco", "pixel", "oneplus", "смартфон")):
        return "smartphones"
    if any(k in value for k in ("macbook", "ноутбук", "laptop", "zenbook", "legion", "ideapad", "titan", "blade", "pavilion", "zephyrus")):
        return "laptops"
    if any(k in value for k in ("ipad", "tab ", "pad ", "планшет")):
        return "tablets"
    if any(k in value for k in ("oled c4", "qled", "tv", "телевизор", "frame")):
        return "tv"
    if any(k in value for k in ("airpods", "wh-1000", "buds", "marshall", "jbl", "sennheiser", "наушник", "колонк")):
        return "audio"
    if any(k in value for k in ("watch", "fenix", "garmin", "часы")):
        return "wearables"
    if any(k in value for k in ("playstation", "xbox", "switch", "steam deck", "quest", "rog ally", "консол")):
        return "gaming"
    if any(k in value for k in ("alpha", "nikon", "canon", "dji", "gopro", "дрон", "камер")):
        return "camera"
    if any(k in value for k in ("odyssey", "ultragear", "ultrasharp", "165hz", "монитор", "monitor")):
        return "monitors"
    if any(k in value for k in ("vacuum", "roborock", "purifier", "deco", "умный дом")):
        return "home"
    return "other"


def seed_database(force: bool = False) -> dict[str, int]:
    """Заполняет базу стартовыми магазинами, товарами, ценами, историей цен и демо-пользователем."""
    rng = random.Random(42)

    with get_session() as session:
        # 0. Стартовые учётные записи для RBAC (Администратор + Демо-покупатель)
        admin_email = "admin@smartprice.kz"
        admin_user = session.scalar(select(User).where(User.email == admin_email))
        admin_was_created = False
        if not admin_user:
            admin_hash = bcrypt.hashpw(b"Admin2026!", bcrypt.gensalt()).decode("utf-8")
            admin_user = User(
                name="Администратор",
                email=admin_email,
                password_hash=admin_hash,
                role="admin",
            )
            session.add(admin_user)
            session.flush()
            admin_was_created = True
        elif admin_user.role != "admin":
            admin_user.role = "admin"

        demo_email = "demo@smartprice.kz"
        demo_user = session.scalar(select(User).where(User.email == demo_email))
        if not demo_user:
            pw_hash = bcrypt.hashpw(b"demo123", bcrypt.gensalt()).decode("utf-8")
            demo_user = User(
                name="Медет (Демо)",
                email=demo_email,
                password_hash=pw_hash,
                role="user",
            )
            session.add(demo_user)
            session.flush()
        elif admin_was_created and demo_user.role == "admin":
            # Одноразовая миграция существующей БД: отделяем демо-покупателя от администратора
            demo_user.role = "user"

        existing_names = set(session.scalars(select(Product.name)))
        upgrade = bool(existing_names) and not force
        applied = session.get(CatalogUpdate, 1)
        accessories_applied = session.get(CatalogUpdate, 2)
        if upgrade and (accessories_applied or (not DEMO_MODE and not ORIGINAL_NAMES.issubset(existing_names))):
            return {"stores": 0, "products": 0, "prices": 0}
        if not applied:
            session.add(CatalogUpdate(version=1))
        if not accessories_applied:
            session.add(CatalogUpdate(version=2))

        # 1. Магазины
        stores_map: dict[str, Store] = {}
        existing_stores = session.scalars(select(Store)).all()
        for s in existing_stores:
            stores_map[s.name] = s

        created_stores = 0
        for name, url in SEED_STORES:
            if name not in stores_map:
                store = Store(name=name, url=url)
                session.add(store)
                session.flush()
                stores_map[name] = store
                created_stores += 1

        all_stores = [stores_map[name] for name, _ in SEED_STORES]

        # 2. Товары, цены и 7-дневная история цен
        created_products = 0
        created_prices = 0
        now = utcnow()

        products = (ACCESSORIES if applied else ADDITIONS) if upgrade else SEED_PRODUCTS
        for idx, (name, cat_key, icon, base_price, img_file, desc) in enumerate(products):
            if name in existing_names:
                continue

            product = Product(
                name=name,
                category_key=cat_key,
                icon=icon,
                image_path=img_file,
                description=desc,
            )
            session.add(product)
            session.flush()
            created_products += 1

            # Выбираем 4-7 магазинов для каждого товара
            store_count = rng.randint(4, min(7, len(all_stores)))
            chosen_stores = rng.sample(all_stores, k=store_count)

            for s_idx, store in enumerate(chosen_stores):
                var = STORE_VARIATIONS[(idx + s_idx) % len(STORE_VARIATIONS)]
                jitter = rng.uniform(-0.015, 0.02)
                raw_price = int(base_price * (1.0 + var + jitter))
                rounded = max(1000, round(raw_price / 1000) * 1000)

                session.add(Price(product_id=product.id, store_id=store.id, price=rounded))
                created_prices += 1

                # Генерируем 7-дневную историю цен для графиков и AI-анализа трендов
                for day_offset in range(6, -1, -1):
                    hist_factor = 1.0 + rng.uniform(-0.04, 0.05) if day_offset > 0 else 1.0
                    hist_price = max(1000, round((rounded * hist_factor) / 1000) * 1000)
                    session.add(
                        PriceHistory(
                            product_id=product.id,
                            store_id=store.id,
                            price=hist_price,
                            recorded_at=now - timedelta(days=day_offset),
                        )
                    )

        if upgrade:
            # Не загружаем повторно исходные прайс-листы и отзывы.
            return {"stores": created_stores, "products": created_products, "prices": created_prices, "upgrade": 1}

        # 4. Несколько стартовых отзывов, рейтингов и поисков для живой аналитики
        if session.scalar(select(func.count(StoreRating.id))) == 0:
            for store in all_stores:
                rating_val = rng.choice([4, 4, 5, 5, 3])
                session.add(StoreRating(store_id=store.id, user_id=demo_user.id, rating=rating_val))

        if session.scalar(select(func.count(Review.id))) == 0:
            sample_reviews = [
                ("iPhone 16 Pro", 5, "Отличный экран 120 Гц и шикарная камера. Нашёл через агрегатор на 25 000 ₸ дешевле!"),
                ("MacBook Air 13 M3", 5, "Тихий, лёгкий, батареи хватает на весь учебный день. Рекомендую."),
                ("PlayStation 5 Slim", 5, "Компактнее обычной версии, игры летают, сравнение цен помогло сэкономить."),
                ("Sony WH-1000XM5", 4, "Шумодав на высшем уровне, но кейс немного крупноват."),
            ]
            for prod_name, rate, text_body in sample_reviews:
                prod = session.scalar(select(Product).where(Product.name == prod_name))
                if prod:
                    session.add(Review(product_id=prod.id, user_id=demo_user.id, rating=rate, text=text_body))

        if session.scalar(select(func.count(SearchHistory.id))) == 0:
            sample_queries = [
                ("iPhone 16", 5),
                ("MacBook", 4),
                ("PlayStation 5", 3),
                ("OLED", 2),
                ("ноутбук", 1),
                ("наушники", 0),
                ("Samsung", 0),
            ]
            for q, days_ago in sample_queries:
                session.add(
                    SearchHistory(
                        user_id=demo_user.id,
                        query=q,
                        created_at=now - timedelta(days=days_ago),
                    )
                )

        return {
            "stores": created_stores,
            "products": created_products,
            "prices": created_prices,
        }
