"""Курси НБУ і конвертація валют."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query

from ..auth import require_api_key
from ..db import get_db
from ..rates import convert, get_rates
from ..schemas import _upper_currency

router = APIRouter(tags=["currency"])


def currency_code(v: str) -> str:
    """Перевірка коду валюти з query-параметра: помилка -> 422, а не 500."""
    try:
        return _upper_currency(v)
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.get("/rates", summary="Офіційні курси НБУ на дату (гривень за 1 одиницю)")
def rates(
    on: date | None = Query(None, alias="date", description="Дата, за замовчуванням сьогодні"),
    currencies: str | None = Query(None, description="Через кому, напр. USD,EUR"),
    key=Depends(require_api_key), conn=Depends(get_db),
):
    all_rates, actual, source = get_rates(conn, on or date.today())
    if currencies:
        wanted = [currency_code(c) for c in currencies.split(",") if c.strip()]
        all_rates = {c: all_rates[c] for c in wanted if c in all_rates}
    return {"base": "UAH", "date": actual, "source": source, "rates": dict(sorted(all_rates.items()))}


@router.get("/convert", summary="Конвертація суми за курсом НБУ")
def convert_amount(
    amount: float = Query(gt=0),
    src: str = Query(alias="from", description="Валюта, з якої конвертуємо"),
    dst: str = Query("UAH", alias="to", description="Валюта, у яку конвертуємо"),
    on: date | None = Query(None, alias="date"),
    key=Depends(require_api_key), conn=Depends(get_db),
):
    src, dst = currency_code(src), currency_code(dst)
    all_rates, actual, source = get_rates(conn, on or date.today())
    result = convert(all_rates, amount, src, dst)
    return {"amount": amount, "from": src, "to": dst, "result": round(result, 2),
            "rate": round(result / amount, 6), "date": actual, "source": source}
