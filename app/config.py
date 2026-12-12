"""Налаштування застосунку. Значення беруться зі змінних середовища, щоб на сервері
їх можна було змінити в unit-файлі systemd, не чіпаючи код."""
import os
from pathlib import Path

# Статична версія застосунку (semver). Змінюється вручну при релізі.
APP_VERSION = "1.0.0"

# автор сервісу (лабораторна робота 6: ендпоінт з іменем і групою)
AUTHOR = "Курлятович Василь"
GROUP = "КІСК-12"

# Корінь репозиторію: звідси читається git-хеш і тут лежить папка data/.
BASE_DIR = Path(__file__).resolve().parent.parent

# Шлях до файлу SQLite.
DB_PATH = Path(os.environ.get("EXPENSES_DB", BASE_DIR / "data" / "expenses.db"))

# Ліміт запитів на один ключ за хвилину (понад ліміт – 429).
RATE_LIMIT_PER_MINUTE = int(os.environ.get("RATE_LIMIT_PER_MINUTE", "60"))

# Адреса API Національного банку України (зовнішнє джерело даних).
NBU_URL = "https://bank.gov.ua/NBUStatService/v1/statdirectory/exchange"

# Звідки браузеру дозволено звертатися до API (CORS): сайт-інтерфейс живе на іншому домені.
CORS_ORIGINS = [o.strip() for o in os.environ.get(
    "CORS_ORIGINS",
    "https://vasyl-kurliatovych.politechlinux.webuniverseua.com,http://localhost:5500,http://127.0.0.1:5500",
).split(",") if o.strip()]
