# SmartPrice. Руководство к защите

Покупатель ищет доступное предложение в пределах бюджета, сравнивает комплектации и получает уведомление при снижении цены. Программа хранит каталог разных магазинов в PostgreSQL. Цены указаны в тенге. Оплата и доставка учебные. Не вводите реальные реквизиты, адреса и телефоны.

## Запуск

Запустите **defense.bat** в корне. Режим защиты использует подключение из локального файла .env, отдельную базу smartprice_defense и локальный анализ без API-ключей. Для первого запуска нужны PostgreSQL и право создавать базы. Данные сохраняются между запусками. Обычный запуск через run.bat использует основную базу.

На другом компьютере скопируйте всю папку dist\SmartPrice и запустите Defense.bat. Установите PostgreSQL и при необходимости создайте рядом с EXE файл .env с параметром DATABASE_URL по образцу .env.example. Не передавайте личные пароли и резервные копии.

| Роль | Почта | Учебный пароль |
|---|---|---|
| Администратор | admin@smartprice.kz | Admin2026! |
| Покупатель | demo@smartprice.kz | demo123 |

## Показ за 5–7 минут

1. Откройте presentation.html в браузере. Стрелки листают страницы, F11 разворачивает окно. Покажите постановку задачи и устройство программы.
2. Войдите как администратор. В разделе «Управление» откройте «Синхронизация цен». Для повторного показа импортируйте 01_start.csv. Если осталась старая подписка на Demo One, удалите её в кабинете.
3. В каталоге наберите Demo. «ҚАЗ» меняет язык каталога, «РУС» возвращает русский. Нажмите «Фильтры», выберите Demo Shop и верхнюю границу 150 000. Предложений нет. Смените магазин на Demo Market. Появится Demo One за 149 990. Сбросьте фильтры.
4. Снова найдите Demo. Добавьте оба телефона в сравнение. Покажите разницу в объёме памяти, частоте экрана и цене. В карточке Demo One нажмите «Следить за ценой» и укажите 140 000 ₸.
5. Под тем же аккаунтом импортируйте 02_sale.csv. Единственная изменённая цена составит 129 990 ₸. Откройте колокольчик и покажите результат. Для подписки покупателя после импорта вернитесь в его учётную запись.
6. Откройте iPhone 16 Pro и вкладку «Графики и динамика». При первом заполнении база содержит семь дней учебной истории. Спустя неделю без обновлений можно показать снимок graph.png. Дневные минимумы считаются по наблюдениям UTC. Пропущенные даты не входят в среднее.
7. При наличии интернета нажмите «Обновить цены с сайтов сейчас». Без сети импортируйте 03_technodom.csv. Завершите показ кнопкой «Отчёт Excel» на той же вкладке.
8. При вопросах про ИИ покажите подбор по бюджету. Локальный режим использует правила и данные каталога. Внешние модели подключаются отдельно в обычном режиме.

## Данные и ограничения

Начальные 63 товара содержат сгенерированные цены и историю. Вымышленные телефоны Demo демонстрируют снижение цены. В 03_technodom.csv сохранены значения пяти карточек Technodom, проверенные 24 декабря 2026 года по местному времени. Каждая строка содержит ссылку. Цены могут измениться. Предложение определяется парой «товар, магазин». При импорте важна одинаковая запись названия и комплектации. Регистр букв роли не играет.

Поля CSV — product, store, price, необязательные product_url, currency, availability и spec:Название. Кодировка UTF-8. Например, spec:ОЗУ, ГБ передаёт размер памяти. Для заголовков с запятыми используйте разделитель «точка с запятой». Часть признаков программа извлекает из описания. Фид имеет приоритет. Пропуски отображаются прочерком. Автосинхронизация работает при запущенном приложении с соответствующими правами.

## Архитектура

```mermaid
flowchart LR
 UI["PySide6"] --> S["Сервисы Python"]
 UI --> I["Импорт CSV и JSON"]
 UI --> W["Рабочий поток Qt"]
 W --> H["HTML через httpx"]
 H --> C["Синхронизация"]
 C --> S
 I --> S
 I --> ORM["SQLAlchemy"]
 C --> ORM
 S --> ORM
 ORM --> DB[("PostgreSQL")]
 S --> R["Excel"]
 UI --> AI["Локальный анализ"]
```

## ER-диаграмма по внешним ключам SQLAlchemy

```mermaid
erDiagram
    products {
        int id PK
        str name 
    }
    stores {
        int id PK
        str name 
    }
    users {
        int id PK
        str name 
    }
    products ||--o{ cart_items : product_id
    stores ||--o{ cart_items : store_id
    users ||--o{ cart_items : user_id
    cart_items {
        int id PK
        int user_id FK
        int product_id FK
        int store_id FK
        int price 
    }
    products ||--o{ favorites : product_id
    users ||--o{ favorites : user_id
    favorites {
        int id PK
        int user_id FK
        int product_id FK
    }
    users ||--o{ orders : user_id
    orders {
        int id PK
        int user_id FK
    }
    products ||--o{ price_alerts : product_id
    users ||--o{ price_alerts : user_id
    price_alerts {
        int id PK
        int user_id FK
        int product_id FK
        int target_price 
    }
    products ||--o{ price_history : product_id
    stores ||--o{ price_history : store_id
    price_history {
        int id PK
        int product_id FK
        int store_id FK
        int price 
        datetime recorded_at 
    }
    products ||--o{ prices : product_id
    stores ||--o{ prices : store_id
    prices {
        int id PK
        int product_id FK
        int store_id FK
        int price 
    }
    products ||--o{ product_specs : product_id
    product_specs {
        int product_id PK,FK
        str label PK
        str value 
    }
    products ||--o{ reviews : product_id
    users ||--o{ reviews : user_id
    reviews {
        int id PK
        int product_id FK
        int user_id FK
    }
    users |o--o{ search_history : user_id
    search_history {
        int id PK
        int user_id FK
    }
    stores ||--o{ store_ratings : store_id
    users ||--o{ store_ratings : user_id
    store_ratings {
        int id PK
        int store_id FK
        int user_id FK
    }
    orders ||--o{ order_items : order_id
    order_items {
        int id PK
        int order_id FK
        int price 
    }
```

## Варианты использования UML

```plantuml
@startuml
left to right direction
actor "Гость" as Guest
actor "Покупатель" as Buyer
actor "Администратор" as Admin
Buyer --|> Guest
Admin --|> Buyer
rectangle SmartPrice {
 Guest --> (Найти и сравнить товары)
 Buyer --> (Подписаться на цену)
 Buyer --> (Оформить учебный заказ)
 Admin --> (Обновить цены)
 Admin --> (Выгрузить отчёт)
 Admin --> (Управлять ролями)
 (Обновить цены) ..> (Проверить подписки) : <<include>>
}
@enduml
```

## Контрольные сценарии

| Действие | Ожидаемый результат | Проверка |
|---|---|---|
| Обработать 199 990.00 ₸ | 199 990 ₸ | test_prices |
| Передать USD или OutOfStock | Парсер отклоняет предложение | test_prices |
| Сравнить 900 с минимумами 1100 и 900 | На 10% ниже среднего | test_prices |
| Ограничить бюджет выбранным магазином | Остаются подходящие предложения | test_smoke |
| Войти как покупатель | Управление скрыто | test_smoke |
| Загрузить два прайс-листа | Срабатывает цель 140 000 ₸ | test_smoke |
| Пометить предложение недоступным | Новая лучшая цена 154 990 ₸ | test_smoke |
| Выгрузить Excel | Архив XLSX содержит четыре листа | test_smoke |

## Обслуживание

Команды PowerShell из корня проекта. Первые две нужны для чистой установки Python 3.11. Последние две для пересборки EXE.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe tests/test_smoke.py
.\.venv\Scripts\python.exe backup.py
.\.venv\Scripts\python.exe -m pip install pyinstaller
.\build.bat
```

Интеграционный тест создаёт временную БД со случайным именем и удаляет её после проверки. Для резервного копирования нужны pg_dump и pg_restore. Копии содержат данные пользователей, храните их локально. Для восстановления создайте отдельную пустую базу smartprice_restore и подставьте имя файла.

```powershell
& "C:\Program Files\PostgreSQL\18\bin\pg_restore.exe" -U postgres -h localhost -d smartprice_restore --no-owner --exit-on-error .\backups\ИМЯ_КОПИИ.dump
```
