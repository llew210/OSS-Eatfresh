import csv
from datetime import date, timedelta
from pathlib import Path

REFERENCE_PATH = (
    Path(__file__).resolve().parent.parent
    / "data" / "reference" / "expiry_reference.csv"
)


def estimate_storage_check_date(name, purchase_date, storage):

    if not isinstance(name, str) or not name.strip():
        raise ValueError("식재료명을 입력해 주세요.")

    name = name.strip()

    if not isinstance(purchase_date, str):
        raise ValueError("구매일을 입력해 주세요.")

    try:
        purchase_on = date.fromisoformat(purchase_date)

        if purchase_on.isoformat() != purchase_date:
            raise ValueError

    except ValueError:
        raise ValueError(
            "구매일은 YYYY-MM-DD 형식의 올바른 날짜여야 합니다."
        ) from None

    if storage not in ("냉장", "냉동", "실온"):
        raise ValueError(
            "보관 방식은 냉장, 냉동, 실온 중 하나여야 합니다."
        )

    with REFERENCE_PATH.open(
        encoding="utf-8-sig", newline=""
    ) as file:

        for row in csv.DictReader(file):

            if (
                row["ingredient_name"] != name
                or row["storage"] != storage
            ):
                continue

            days = row["purchase_based_days"].strip()

            if not days:
                return None

            try:
                days = int(days)

                if days <= 0:
                    raise ValueError

            except ValueError:
                raise ValueError(
                    f"{name}의 CSV 참고 일수가 올바르지 않습니다."
                ) from None

            try:
                return (
                    purchase_on + timedelta(days=days)
                ).isoformat()

            except OverflowError:
                raise ValueError(
                    f"{name}의 참고 일수가 계산 범위를 초과했습니다."
                ) from None

    return None