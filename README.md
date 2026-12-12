# Expense Tracker API

Курсова робота з дисципліни «Мережні інформаційні технології».
Виконав: ст. гр. КІСК-12 Курлятович В. І.

REST API для обліку витрат і доходів у різних валютах. Суми автоматично
перераховуються за **офіційним курсом НБУ** на дату кожної транзакції.

- API: `https://api.vasyl-kurliatovych.politechlinux.webuniverseua.com`
- Документація Swagger: `/docs`, карта ендпоінтів: `/endpoints`
- Інтерфейс: `https://vasyl-kurliatovych.politechlinux.webuniverseua.com/app/`

## Стек

Python 3 · FastAPI · SQLite · uvicorn · Nginx (reverse proxy, HTTPS) · Let's Encrypt · systemd

## Як проходить запит

```
клієнт ──HTTPS:443──> Nginx (TLS, api.<домен>) ──HTTP──> uvicorn 127.0.0.1:8000 ──> FastAPI ──> SQLite
                                                                                  └──> API НБУ (курси)
```

Nginx розшифровує TLS сертифікатом Let's Encrypt і передає запит застосунку,
який слухає лише локальний інтерфейс, тож напряму ззовні він недоступний.

## Інтерфейс

Статична сторінка (`web/`: HTML + CSS + JavaScript без фреймворків), яку віддає Nginx основного домену
за адресою `/app/`. Користувач вводить ключ API, сторінка зберігає його в `localStorage` і всі запити
робить через `fetch()` з заголовком `X-API-Key`: транзакції за місяць, підсумки, бюджети, конвертер.

Сайт і API живуть на різних доменах, тому в API увімкнено **CORS** для основного домену
(`CORS_ORIGINS` в `app/config.py`): браузер спершу шле preflight-запит `OPTIONS`, і лише отримавши
дозвіл, надсилає запит із ключем. Локально: `python -m http.server 5500 --directory web`,
сторінка `http://localhost:5500/?api=http://127.0.0.1:8000`.

## Автентифікація

Кожен запит (крім службових) містить заголовок `X-API-Key`.
Без ключа або з невірним/вимкненим ключем – `401 Unauthorized`.

Ключі створюються на сервері командою і показуються **один раз**:

```bash
python -m app.manage create-key "назва"
python -m app.manage list-keys
python -m app.manage revoke-key 2
```

У базі зберігається лише SHA-256-хеш ключа (таблиця `api_keys`), тому з бази ключ не відновити.
Кожен ключ бачить лише свої категорії, транзакції та бюджети.

## Обмеження частоти та журнал

- Не більше **60 запитів за хвилину** на ключ (ковзне вікно). Понад ліміт – `429 Too Many Requests`
  із заголовком `Retry-After`. У кожній відповіді є `X-RateLimit-Limit` і `X-RateLimit-Remaining`.
- Кожен запит пишеться в таблицю `request_log`: час, ключ, метод, шаблон шляху, статус, тривалість.
  Статистика свого ключа – `GET /me/usage`.

## Зовнішнє джерело: API НБУ

`https://bank.gov.ua/NBUStatService/v1/statdirectory/exchange?date=YYYYMMDD&json`

1. Курс на дату вже є в таблиці `rates` → беремо з кешу (минулі курси не змінюються).
2. Немає → запит до НБУ, відповідь зберігається в кеш (`source: "nbu"`).
3. НБУ недоступний або курсу ще немає → останній збережений курс на ранішу дату (`source: "fallback"`).
4. Кеш порожній → `503 Service Unavailable`.

## Версія

`GET /version` → `{"version": "1.0.0", "git_commit": "caed93f", "author": "Курлятович Василь", "group": "КІСК-12"}`.
Статична версія – `APP_VERSION` в `app/config.py`; хеш коміту визначається автоматично
командою `git rev-parse --short HEAD` під час запуску (запасний варіант – змінна `GIT_COMMIT`).

## Ендпоінти

Службові (без ключа) – 3, основні (з ключем) – 19.

| Метод | Шлях | Ключ | Опис |
|---|---|---|---|
| GET | `/health` | ні | Чи працює сервіс |
| GET | `/version` | ні | Версія застосунку, git-коміт, автор і група |
| GET | `/endpoints` | ні | Карта ендпоінтів |
| GET | `/me` | так | Інформація про поточний ключ |
| GET | `/me/usage` | так | Статистика запитів цього ключа за 24 години |
| GET | `/categories` | так | Список категорій |
| POST | `/categories` | так | Створити категорію |
| GET | `/categories/{cat_id}` | так | Одна категорія |
| PATCH | `/categories/{cat_id}` | так | Змінити категорію |
| DELETE | `/categories/{cat_id}` | так | Видалити категорію |
| GET | `/transactions` | так | Список транзакцій (фільтри `date_from`, `date_to`, `category_id`, `kind`, `limit`, `offset`) |
| POST | `/transactions` | так | Додати транзакцію |
| GET | `/transactions/{tx_id}` | так | Одна транзакція |
| PATCH | `/transactions/{tx_id}` | так | Змінити транзакцію |
| DELETE | `/transactions/{tx_id}` | так | Видалити транзакцію |
| GET | `/budgets?month=YYYY-MM` | так | Бюджети за місяць і скільки вже витрачено |
| PUT | `/budgets` | так | Встановити бюджет (створює або оновлює) |
| DELETE | `/budgets/{budget_id}` | так | Видалити бюджет |
| GET | `/reports/monthly?month=&currency=` | так | Підсумок за місяць: доходи, витрати, баланс |
| GET | `/reports/categories?date_from=&date_to=` | так | Суми й частки за категоріями за період |
| GET | `/rates?date=&currencies=` | так | Офіційні курси НБУ на дату |
| GET | `/convert?amount=&from=&to=&date=` | так | Конвертація суми за курсом НБУ |

### Приклади

```bash
API=https://api.vasyl-kurliatovych.politechlinux.webuniverseua.com
KEY=etk_...

curl $API/version
curl -H "X-API-Key: $KEY" -X POST $API/categories -H "Content-Type: application/json" \
     -d '{"name": "Їжа", "kind": "expense"}'
curl -H "X-API-Key: $KEY" -X POST $API/transactions -H "Content-Type: application/json" \
     -d '{"category_id": 1, "amount": 20, "currency": "USD", "date": "2026-12-10", "note": "обід"}'
curl -H "X-API-Key: $KEY" "$API/reports/monthly?month=2026-12&currency=UAH"
curl -H "X-API-Key: $KEY" "$API/convert?amount=100&from=USD&to=EUR"
```

## Коди відповідей

| Код | Коли |
|---|---|
| 200 / 201 / 204 | успіх / створено / видалено |
| 401 | немає ключа або ключ невірний |
| 404 | об'єкта немає (або він належить іншому ключу) |
| 409 | дублікат назви категорії; категорія використовується |
| 422 | невірні дані (від'ємна сума, погана дата, невідома валюта) |
| 429 | перевищено ліміт запитів |
| 503 | курси НБУ недоступні й кеш порожній |

## Локальний запуск і тести

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt     # Linux: .venv/bin/pip
.venv/Scripts/python -m app.manage create-key dev
.venv/Scripts/uvicorn app.main:app --reload
.venv/Scripts/python -m pytest                     # тести не ходять в інтернет: НБУ підмінено
```

## Розгортання на сервері

```bash
git clone <repo> ~/expense-tracker-api && cd ~/expense-tracker-api
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
sudo cp deploy/expense-api.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now expense-api
sudo cp deploy/nginx-api.conf /etc/nginx/sites-available/api.<домен>.conf   # + symlink у sites-enabled
# ім'я api.<домен> довше 64 символів -> у /etc/nginx/nginx.conf: server_names_hash_bucket_size 128;
# один сертифікат на обидва імена (розширення сертифіката основного домену, --expand)
sudo certbot certonly --webroot -w /var/www/html --cert-name <домен> -d <домен> -d api.<домен> --expand
sudo nginx -t && sudo systemctl reload nginx
```

Оновлення: `deploy/update.sh` (git pull, залежності, перезапуск служби, копіювання `web/` у `/var/www/html/app/`).

## Структура

```
app/
  main.py          застосунок, middleware журналу, службові ендпоінти
  config.py        налаштування (версія, шлях до БД, ліміт)
  db.py            схема SQLite і підключення
  auth.py          перевірка X-API-Key і rate limit
  rates.py         курси НБУ: запит, кеш, запасний варіант
  version.py       git-хеш коміту
  schemas.py       Pydantic-моделі (валідація вводу/виводу)
  manage.py        CLI для ключів
  routers/         categories, transactions, reports (бюджети+звіти), currency
web/               інтерфейс (index.html, app.js, style.css)
deploy/            systemd-служба, конфіг Nginx, скрипт оновлення
tests/             pytest
```
