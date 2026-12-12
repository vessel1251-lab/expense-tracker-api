#!/usr/bin/env bash
# Оновлення на сервері: свіжий код з GitHub, залежності, перезапуск API, файли інтерфейсу.
# Запуск: ~/expense-tracker-api/deploy/update.sh
set -euo pipefail
cd "$(dirname "$0")/.."

git pull --ff-only
.venv/bin/pip install -q -r requirements.txt
sudo systemctl restart expense-api

# Інтерфейс – статичні файли, їх віддає Nginx основного домену за адресою /app/
sudo mkdir -p /var/www/html/app
sudo cp web/* /var/www/html/app/

sleep 2
systemctl is-active expense-api
curl -s http://127.0.0.1:8000/version; echo
