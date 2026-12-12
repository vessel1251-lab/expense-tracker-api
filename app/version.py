"""Git-версія застосунку визначається автоматично під час запуску, а не вписується вручну."""
import os
import subprocess
from functools import lru_cache

from .config import BASE_DIR


@lru_cache
def git_commit() -> str:
    # 1) Якщо запускаємо з git-репозиторію (так і є на сервері) – питаємо git.
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=BASE_DIR, capture_output=True, text=True, timeout=5,
        )
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    # 2) Запасний варіант: змінна середовища (наприклад, у Docker без .git).
    return os.environ.get("GIT_COMMIT", "unknown")
