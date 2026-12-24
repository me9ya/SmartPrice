"""Демокомплектации по моделям. Цена новых товаров в тысячах тенге."""

SPECS = {}
ADDITIONS = []


def group(category, icon, columns, rows, **common):
    labels = columns.split("|")
    for line in rows.strip().splitlines():
        name, price, *values = line.split("|")
        if name in SPECS or len(values) != len(labels):
            raise ValueError(name)
        SPECS[name] = {**dict(zip(labels, values)), **common}
        if price:
            ADDITIONS.append((name, category, icon, int(price)*1000, "", " · ".join(values[:3])))


group("smartphones", "📱", "Диагональ|Процессор|Дисплей|Экран, Гц|ОЗУ, ГБ|Память, ГБ|Основная камера|Защита|Сеть", """
iPhone 16 Pro Max||6,9″|A18 Pro|OLED|120|8|256|48 МП|IP68|5G
iPhone 16 Pro||6,3″|A18 Pro|OLED|120|8|128|48 МП|IP68|5G
iPhone 16||6,1″|A18|OLED|60|8|128|48 МП|IP68|5G
iPhone 16 Plus|499|6,7″|A18|OLED|60|8|128|48 МП|IP68|5G
iPhone 16e|335|6,1″|A18|OLED|60|8|128|48 МП|IP68|5G
iPhone 15|345|6,1″|A16 Bionic|OLED|60|6|128|48 МП|IP68|5G
iPhone 15 Pro|475|6,1″|A17 Pro|OLED|120|8|128|48 МП|IP68|5G
iPhone 14|284|6,1″|A15 Bionic|OLED|60|6|128|12 МП|IP68|5G
iPhone 13|239|6,1″|A15 Bionic|OLED|60|4|128|12 МП|IP68|5G
Samsung Galaxy S25 Ultra||6,9″|Snapdragon 8 Elite|Dynamic AMOLED 2X|120|12|256|200 МП|IP68|5G
Samsung Galaxy S25||6,2″|Snapdragon 8 Elite|Dynamic AMOLED 2X|120|12|128|50 МП|IP68|5G
Samsung Galaxy S25+|535|6,7″|Snapdragon 8 Elite|Dynamic AMOLED 2X|120|12|256|50 МП|IP68|5G
Samsung Galaxy S24 Ultra|545|6,8″|Snapdragon 8 Gen 3|Dynamic AMOLED 2X|120|12|256|200 МП|IP68|5G
Samsung Galaxy S24 FE|298|6,7″|Exynos 2400e|Dynamic AMOLED 2X|120|8|128|50 МП|IP68|5G
Samsung Galaxy A55||6,6″|Exynos 1480|Super AMOLED|120|8|128|50 МП|IP67|5G
Samsung Galaxy A56|215|6,7″|Exynos 1580|Super AMOLED|120|8|256|50 МП|IP67|5G
Samsung Galaxy A36 Awesome Black 8/128||6,7″|Snapdragon 6 Gen 3|Super AMOLED|120|8|128|50 МП|IP67|5G
Samsung Galaxy A36 Awesome Black 8/256||6,7″|Snapdragon 6 Gen 3|Super AMOLED|120|8|256|50 МП|IP67|5G
Samsung Galaxy A26 Mint 6/128||6,7″|Exynos 1380|Super AMOLED|120|6|128|50 МП|IP67|5G
Samsung Galaxy A26 Black 6/128||6,7″|Exynos 1380|Super AMOLED|120|6|128|50 МП|IP67|5G
Samsung Galaxy A16 Gray 128||6,7″|Helio G99|Super AMOLED|90|6|128|50 МП|IP54|4G
Xiaomi 14 Ultra||6,73″|Snapdragon 8 Gen 3|AMOLED|120|16|512|50 МП|IP68|5G
Xiaomi 14||6,36″|Snapdragon 8 Gen 3|AMOLED|120|12|256|50 МП|IP68|5G
Xiaomi Redmi Note 13 Pro||6,67″|Helio G99 Ultra|AMOLED|120|8|256|200 МП|IP54|4G
Google Pixel 9 Pro||6,3″|Tensor G4|LTPO OLED|120|16|128|50 МП|IP68|5G
Google Pixel 9|375|6,3″|Tensor G4|OLED|120|12|128|50 МП|IP68|5G
Google Pixel 8a|215|6,1″|Tensor G3|OLED|120|8|128|64 МП|IP67|5G
POCO X6 Pro||6,67″|Dimensity 8300 Ultra|AMOLED|120|12|512|64 МП|IP54|5G
POCO F6|199|6,67″|Snapdragon 8s Gen 3|AMOLED|120|12|512|50 МП|IP64|5G
OnePlus 12||6,82″|Snapdragon 8 Gen 3|LTPO AMOLED|120|16|512|50 МП|IP65|5G
OnePlus 13|435|6,82″|Snapdragon 8 Elite|LTPO AMOLED|120|16|512|50 МП|IP69|5G
Смартфон Demo One||6,5″|8 ядер, 2 ГГц|IPS|90|8|128|48 МП|IP54|4G
Смартфон Demo Plus||6,7″|8 ядер, 2,6 ГГц|AMOLED|120|12|256|64 МП|IP67|5G
""")

for name, specs in SPECS.items():
    specs["ОС"] = "iOS" if name.startswith("iPhone") else "Android"
    specs["Разъём"] = "Lightning" if name in ("iPhone 13", "iPhone 14") else "USB-C"
    if name.startswith(("Samsung Galaxy A", "Смартфон Demo")):
        specs["Аккумулятор, мАч"] = "5000"


group("laptops", "💻", "Диагональ|Процессор|Видеокарта|ОЗУ, ГБ|SSD|Дисплей|Разрешение|Экран, Гц", """
MacBook Pro 16 M4||16,2″|Apple M4 Pro|Apple GPU 20 ядер|24|512 ГБ|Liquid Retina XDR|3456 × 2234|120
MacBook Pro 14 M4||14,2″|Apple M4|Apple GPU 10 ядер|16|512 ГБ|Liquid Retina XDR|3024 × 1964|120
MacBook Air 13 M3||13,6″|Apple M3|Apple GPU 8 ядер|16|256 ГБ|Liquid Retina|2560 × 1664|60
MacBook Air 15 M3|680|15,3″|Apple M3|Apple GPU 10 ядер|16|512 ГБ|Liquid Retina|2880 × 1864|60
MacBook Air 13 M2|425|13,6″|Apple M2|Apple GPU 8 ядер|8|256 ГБ|Liquid Retina|2560 × 1664|60
MacBook Air 13 M4|595|13,6″|Apple M4|Apple GPU 8 ядер|16|256 ГБ|Liquid Retina|2560 × 1664|60
MacBook Air 15 M4|710|15,3″|Apple M4|Apple GPU 10 ядер|16|512 ГБ|Liquid Retina|2880 × 1864|60
ASUS ROG Zephyrus G14||14″|Ryzen 9 8945HS|GeForce RTX 4060|16|1 ТБ|OLED|2880 × 1800|120
ASUS ZenBook 14 OLED||14″|Core Ultra 7 155H|Intel Arc|16|1 ТБ|OLED|2880 × 1800|120
Lenovo Legion Pro 5||16″|Core i7-14700HX|GeForce RTX 4070|32|1 ТБ|IPS|2560 × 1600|240
Lenovo IdeaPad Slim 5||14″|Ryzen 5 7530U|AMD Radeon|16|512 ГБ|IPS|1920 × 1200|60
MSI Titan GT77||17,3″|Core i9-13980HX|GeForce RTX 4090|64|2 ТБ|Mini LED|3840 × 2160|144
Razer Blade 15||15,6″|Core i7-13800H|GeForce RTX 4070|16|1 ТБ|IPS|2560 × 1440|240
HP Pavilion 15||15,6″|Core i5-1235U|Intel Iris Xe|16|512 ГБ|IPS|1920 × 1080|60
ASUS TUF Gaming A15|445|15,6″|Ryzen 7 7735HS|GeForce RTX 4060|16|512 ГБ|IPS|1920 × 1080|144
Lenovo LOQ 15|395|15,6″|Core i5-12450HX|GeForce RTX 4050|16|512 ГБ|IPS|1920 × 1080|144
Acer Nitro V 15|410|15,6″|Core i5-13420H|GeForce RTX 4050|16|512 ГБ|IPS|1920 × 1080|144
Lenovo ThinkPad T14 Gen 4|525|14″|Ryzen 7 PRO 7840U|Radeon 780M|32|1 ТБ|IPS|1920 × 1200|60
""")

group("tablets", "📲", "Диагональ|Дисплей|Процессор|Экран, Гц|ОЗУ, ГБ|Память, ГБ|Разрешение|Поддержка стилуса", """
iPad Pro 13 M4||13″|Tandem OLED|Apple M4|120|8|256|2752 × 2064|Apple Pencil Pro
iPad Air 11 M2||11″|Liquid Retina|Apple M2|60|8|128|2360 × 1640|Apple Pencil Pro
iPad Air 13 M2|495|13″|Liquid Retina|Apple M2|60|8|128|2732 × 2048|Apple Pencil Pro
iPad Pro 11 M4|645|11″|Tandem OLED|Apple M4|120|8|256|2420 × 1668|Apple Pencil Pro
iPad mini A17 Pro|295|8,3″|Liquid Retina|Apple A17 Pro|60|8|128|2266 × 1488|Apple Pencil Pro
Samsung Galaxy Tab S9 Ultra||14,6″|Dynamic AMOLED 2X|Snapdragon 8 Gen 2|120|12|256|2960 × 1848|S Pen
Samsung Galaxy Tab S9 FE||10,9″|LCD|Exynos 1380|90|6|128|2304 × 1440|S Pen
Samsung Galaxy Tab S9|355|11″|Dynamic AMOLED 2X|Snapdragon 8 Gen 2|120|8|128|2560 × 1600|S Pen
Xiaomi Pad 6||11″|IPS|Snapdragon 870|144|8|256|2880 × 1800|Xiaomi Smart Pen 2
Xiaomi Pad 7|225|11,2″|IPS|Snapdragon 7+ Gen 3|144|8|256|3200 × 2136|Xiaomi Focus Pen
""")

group("tv", "📺", "Диагональ|Дисплей|Платформа|Экран, Гц|HDMI, шт.|HDR|Звук|Серия", """
LG OLED C4 55"||55″|OLED evo|webOS|120|4|Dolby Vision, HDR10, HLG|40 Вт|C4
LG OLED C4 65"||65″|OLED evo|webOS|120|4|Dolby Vision, HDR10, HLG|40 Вт|C4
LG OLED C4 42"|345|42″|OLED evo|webOS|120|4|Dolby Vision, HDR10, HLG|20 Вт|C4
LG OLED C4 48"|390|48″|OLED evo|webOS|120|4|Dolby Vision, HDR10, HLG|40 Вт|C4
LG OLED C4 77"|1090|77″|OLED evo|webOS|120|4|Dolby Vision, HDR10, HLG|40 Вт|C4
Samsung QLED 65" 4K||65″|QLED|Tizen|60|3|HDR10+, HLG|20 Вт|Q60D
Samsung Frame TV 55"||55″|Матовый QLED|Tizen|120|4|HDR10+, HLG|40 Вт|LS03D
Samsung QLED Q60D 43"|208|43″|QLED|Tizen|60|3|HDR10+, HLG|20 Вт|Q60D
Xiaomi TV A Pro 55"||55″|QLED|Google TV|60|3|HDR10, HLG|2 × 10 Вт|A Pro 2025
TCL 55" QLED||55″|QLED|Google TV|60|3|Dolby Vision, HDR10+|2 × 10 Вт|C655
""", Разрешение="3840 × 2160 (4K UHD)")


group("audio", "🎧", "Тип|Подключение|Автономность|Шумоподавление|Зарядка|Защита", """
AirPods Pro 2||Внутриканальные|Bluetooth 5.3|До 6 ч с ANC|Активное|USB-C, MagSafe|IP54
Sony WH-1000XM5||Полноразмерные|Bluetooth 5.2, 3,5 мм|До 30 ч с ANC|Активное|USB-C|Без рейтинга IP
Samsung Galaxy Buds3 Pro||Внутриканальные|Bluetooth 5.4|До 6 ч с ANC|Активное|USB-C, Qi|IP57 (наушники)
Marshall Major V||Накладные|Bluetooth 5.3, 3,5 мм|Более 100 ч|Пассивное|USB-C, Qi|Без рейтинга IP
Sennheiser Momentum 4||Полноразмерные|Bluetooth 5.2, кабель|До 60 ч с ANC|Активное|USB-C|Без рейтинга IP
Sony WH-1000XM4|122|Полноразмерные|Bluetooth 5.0, 3,5 мм|До 30 ч с ANC|Активное|USB-C|Без рейтинга IP
Sony WF-1000XM5|114|Внутриканальные|Bluetooth 5.3|До 8 ч с ANC|Активное|USB-C, Qi|IPX4
AirPods 4|78|Вкладыши|Bluetooth 5.3|До 5 ч|Нет|USB-C|IP54
Samsung Galaxy Buds FE|39|Внутриканальные|Bluetooth 5.2|До 6 ч с ANC|Активное|USB-C|IPX2
JBL Tune 520BT|24|Накладные|Bluetooth 5.3|До 57 ч|Пассивное|USB-C|Без рейтинга IP
""", Микрофон="Есть")

group("audio", "🔊", "Тип|Подключение|Автономность|Мощность|Зарядка|Защита|Вес|Пауэрбанк", """
JBL Charge 5||Портативная колонка|Bluetooth 5.1|До 20 ч|40 Вт|USB-C|IP67|960 г|Есть
JBL Flip 6|46|Портативная колонка|Bluetooth 5.1|До 12 ч|30 Вт|USB-C|IP67|550 г|Нет
JBL Go 4|19|Портативная колонка|Bluetooth 5.3|До 7 ч|4,2 Вт|USB-C|IP67|190 г|Нет
""")

group("wearables", "⌚", "Корпус|Дисплей|Автономность|Материал|Водостойкость|Навигация|Совместимость", """
Apple Watch Series 10||46 мм|LTPO OLED|До 18 ч|Алюминий|50 м|GPS|iPhone
Apple Watch Ultra 2||49 мм|LTPO OLED|До 36 ч|Титан|100 м|GPS L1 + L5|iPhone
Samsung Galaxy Watch 7||44 мм|Super AMOLED|До 40 ч|Алюминий|5 ATM|GPS L1 + L5|Android
Garmin Fenix 8||47 мм|AMOLED|До 16 дней|Сталь, полимер|10 ATM|Многодиапазонная GNSS|Android, iOS
Huawei Watch GT 5 Pro||46 мм|AMOLED|До 14 дней|Титан|5 ATM|Двухчастотная GNSS|Android, iOS
Apple Watch SE 2|122|40 мм|LTPO OLED|До 18 ч|Алюминий|50 м|GPS|iPhone
Samsung Galaxy Watch Ultra|235|47 мм|Super AMOLED|До 60 ч без AOD|Титан|10 ATM|GPS L1 + L5|Android
Garmin Forerunner 265|205|46 мм|AMOLED|До 13 дней|Полимер|5 ATM|Многодиапазонная GNSS|Android, iOS
Huawei Watch GT 5|89|46 мм|AMOLED|До 14 дней|Сталь|5 ATM|Двухчастотная GNSS|Android, iOS
""", Пульсометр="Оптический")

group("gaming", "🎮", "Тип|Процессор|Накопитель|Разрешение|Частота вывода|Расширение памяти|Управление|Подключение", """
PlayStation 5 Slim||Стационарная|AMD Zen 2|SSD 1 ТБ|До 4K в играх|До 120 Гц|M.2 NVMe|DualSense|HDMI 2.1, Wi-Fi 6
Xbox Series X||Стационарная|AMD Zen 2|SSD 1 ТБ|До 4K в играх|До 120 Гц|Карта Xbox Storage|Xbox Controller|HDMI 2.1, Wi-Fi 5
Nintendo Switch OLED||Гибридная|NVIDIA Tegra|64 ГБ|1280 × 720 (OLED)|60 Гц|microSDXC|Съёмные Joy-Con|Wi-Fi 5, USB-C
Steam Deck OLED||Портативная|AMD Zen 2|SSD 512 ГБ|1280 × 800 (OLED)|90 Гц|microSDXC|Стики, трекпады|Wi-Fi 6E, USB-C
Meta Quest 3||VR-гарнитура|Snapdragon XR2 Gen 2|512 ГБ|2064 × 2208 на глаз|До 120 Гц|Нет|Touch Plus|Wi-Fi 6E, USB-C
ASUS ROG Ally||Портативная|Ryzen Z1 Extreme|SSD 512 ГБ|1920 × 1080 (IPS)|120 Гц|microSD|Стики, сенсорный экран|Wi-Fi 6E, USB-C
Xbox Series S|159|Стационарная|AMD Zen 2|SSD 512 ГБ|1440p в играх|До 120 Гц|Карта Xbox Storage|Xbox Controller|HDMI 2.1, Wi-Fi 5
Nintendo Switch Lite|99|Портативная|NVIDIA Tegra|32 ГБ|1280 × 720 (LCD)|60 Гц|microSDXC|Встроенные кнопки|Wi-Fi 5, USB-C
Steam Deck LCD|215|Портативная|AMD Zen 2|SSD 256 ГБ|1280 × 800 (LCD)|60 Гц|microSDXC|Стики, трекпады|Wi-Fi 5, USB-C
ASUS ROG Ally X|418|Портативная|Ryzen Z1 Extreme|SSD 1 ТБ|1920 × 1080 (IPS)|120 Гц|microSD|Стики, сенсорный экран|Wi-Fi 6E, USB-C
""")


group("camera", "📷", "Тип|Матрица|Фото|Видео|Стабилизация|Оптика|Карты памяти|Связь", """
Sony Alpha A7 IV||Беззеркальная|Полный кадр|33 МП|4K 60p|5 осей|Sony E|SD UHS-II, CFexpress A|Wi-Fi, Bluetooth
Nikon Z6 III||Беззеркальная|Полный кадр|24,5 МП|6K 60p RAW|5 осей|Nikon Z|SD UHS-II, CFexpress B|Wi-Fi, Bluetooth
Canon EOS R8||Беззеркальная|Полный кадр|24,2 МП|4K 60p|Цифровая для видео|Canon RF|SD UHS-II|Wi-Fi, Bluetooth
DJI Mini 4 Pro (дрон)||Квадрокоптер|1/1,3″ CMOS|48 МП|4K 60p HDR|Подвес по 3 осям|24 мм экв., f/1,7|microSDXC|DJI O4
GoPro Hero 13||Экшн-камера|1/1,9″ CMOS|27 МП|5,3K 60p|HyperSmooth 6.0|Модули HB-Series|microSDXC|Wi-Fi, Bluetooth
Canon EOS R50|315|Беззеркальная|APS-C|24,2 МП|4K 30p|Цифровая для видео|Canon RF / RF-S|SD UHS-I|Wi-Fi, Bluetooth
Sony Alpha A6700|685|Беззеркальная|APS-C|26 МП|4K 120p|5 осей|Sony E|SD UHS-II|Wi-Fi, Bluetooth
Nikon Z5|455|Беззеркальная|Полный кадр|24,3 МП|4K 30p|5 осей|Nikon Z|2 × SD UHS-II|Wi-Fi, Bluetooth
DJI Osmo Action 4|137|Экшн-камера|1/1,3″ CMOS|10 МП|4K 120p|RockSteady 3.0|Угол обзора 155°|microSDXC|Wi-Fi, Bluetooth
""")

group("monitors", "🖥️", "Диагональ|Дисплей|Разрешение|Экран, Гц|Формат|Отклик|Видеовходы|Модель", """
Samsung Odyssey G9 49"||49″|VA, 1000R|5120 × 1440|240|32:9|1 мс GtG|HDMI, DisplayPort|G95T
LG UltraGear 27" 4K||27″|Nano IPS|3840 × 2160|144|16:9|1 мс GtG|HDMI, DisplayPort|27GN950-B
Dell UltraSharp 27" 4K||27″|IPS Black|3840 × 2160|60|16:9|5 мс GtG|HDMI, DP, USB-C|U2723QE
AOC 27" 165Hz||27″|IPS|1920 × 1080|165|16:9|1 мс MPRT|HDMI, DP, VGA|27G2SP
Dell UltraSharp U3223QE|325|31,5″|IPS Black|3840 × 2160|60|16:9|5 мс GtG|HDMI, DP, USB-C|U3223QE
LG UltraGear 27GP850-B|154|27″|Nano IPS|2560 × 1440|165|16:9|1 мс GtG|HDMI, DisplayPort|27GP850-B
AOC 24G2SP|75|23,8″|IPS|1920 × 1080|165|16:9|1 мс MPRT|HDMI, DP, VGA|24G2SP
ASUS ProArt PA278QV|172|27″|IPS|2560 × 1440|75|16:9|5 мс GtG|HDMI, DP, miniDP, DVI|PA278QV
""")

group("home", "🏠", "Тип|Уборка|Навигация|Всасывание|Аккумулятор, мАч|Станция|Приложение", """
Xiaomi Robot Vacuum S20+||Робот-пылесос|Сухая и влажная|Лидар|6000 Па|5200|Зарядка|Xiaomi Home
Roborock S8 Pro Ultra||Робот-пылесос|Сухая и влажная|Лидар|6000 Па|5200|Самоочистка, сушка|Roborock
Xiaomi Robot Vacuum S20|98|Робот-пылесос|Сухая и влажная|Лидар|5000 Па|3200|Зарядка|Xiaomi Home
Roborock Q8 Max+|245|Робот-пылесос|Сухая и влажная|Лидар|5500 Па|5200|Автовыгрузка пыли|Roborock
""", Связь="Wi-Fi 2,4 ГГц")

group("home", "🏠", "Тип|Модель|Площадь|Очистка воздуха|Датчик|Приложение|Связь", """
Xiaomi Smart Air Purifier||Очиститель воздуха|4 Lite|25–43 м²|360 м³/ч|PM2.5|Xiaomi Home|Wi-Fi 2,4 ГГц
Xiaomi Smart Air Purifier 4 Pro|105|Очиститель воздуха|4 Pro|35–60 м²|500 м³/ч|PM2.5, PM10|Xiaomi Home|Wi-Fi 2,4 ГГц
Xiaomi Smart Air Purifier 4 Compact|43|Очиститель воздуха|4 Compact|16–27 м²|230 м³/ч|PM2.5|Xiaomi Home|Wi-Fi 2,4 ГГц
""")

group("home", "🏠", "Тип|Стандарт|Класс скорости|Диапазоны|Порты на модуль|Приложение|Шифрование", """
TP-Link Deco XE75 WiFi 6||Mesh-система|Wi-Fi 6E|AXE5400|2,4 / 5 / 6 ГГц|3 × 1 Гбит/с|TP-Link Deco|WPA3
TP-Link Deco X50|58|Mesh-система|Wi-Fi 6|AX3000|2,4 / 5 ГГц|3 × 1 Гбит/с|TP-Link Deco|WPA3
""")

ACCESSORY_START = len(ADDITIONS)
group("mice", "🖱", "Тип|Подключение|Сенсор|Чувствительность|Вес|Питание|Назначение", """
Logitech G102 LIGHTSYNC|11|Проводная мышь|USB|Оптический|8000 DPI|85 г|От USB|Игры
Logitech G305 LIGHTSPEED|23|Беспроводная мышь|USB-приёмник|HERO|12000 DPI|99 г|1 × AA|Игры
Logitech MX Master 3S|56|Беспроводная мышь|Bluetooth, Logi Bolt|Darkfield|8000 DPI|141 г|USB-C|Работа
""")
ACCESSORIES = ADDITIONS[ACCESSORY_START:]
