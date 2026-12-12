"""Налаштування застосунку. Значення беруться зі змінних середовища, щоб на сервері
їх можна було змінити в unit-файлі systemd, не чіпаючи код."""
import os
from pathlib import Path

# Статична версія застосунку (semver). Змінюється вручну при релізі.
APP_VERSION = "1.0.0"

# Корінь репозиторію: звідси читається git-хеш і тут лежить папка data/.
BASE_DIR = Path(__file__).resolve().parent.parent

# Шлях до файлу SQLite.
DB_PATH = Path(os.environ.get("EXPENSES_DB", BASE_DIR / "data" / "expenses.db"))

# Ліміт запитів на один ключ за хвилину (понад ліміт – 429).
RATE_LIMIT_PER_MINUTE = int(os.environ.get("RATE_LIMIT_PER_MINUTE", "60"))

# Адреса API Національного банку України (зовнішнє джерело даних).
NBU_URL = "https://bank.gov.ua/NBUStatService/v1/statdirectory/exchange"
