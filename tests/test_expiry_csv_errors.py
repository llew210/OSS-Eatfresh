import csv
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from src.expiry import estimate_storage_check_date


invalid_days = [
    "abc",
    "7일",
    "-7",
    "0",
    "3.5",
    "9999999999",
]

success_count = 0

with TemporaryDirectory() as temp_dir:

    temp_path = Path(temp_dir) / "test_expiry.csv"

    for days in invalid_days:

        # 임시 CSV 파일 작성
        with temp_path.open(
            "w", encoding="utf-8-sig", newline=""
        ) as file:

            writer = csv.writer(file)

            writer.writerow([
                "ingredient_name",
                "storage",
                "purchase_based_days"
            ])

            writer.writerow(["두부", "냉장", days])

        print(f"\n참고 일수: {days}")

        # 실제 CSV 대신 임시 CSV 사용
        with patch("src.expiry.REFERENCE_PATH", temp_path):

            try:
                result = estimate_storage_check_date(
                    "두부", "2026-11-30", "냉장"
                )

                print("테스트 실패:", result)

            except ValueError as e:
                print("테스트 성공")
                print("오류 내용:", e)
                success_count += 1

            except Exception as e:
                print("테스트 실패:", type(e).__name__, e)

    # 존재하지 않는 CSV 파일 테스트
    print("\n===== CSV 파일 누락 테스트 =====")

    missing_path = Path(temp_dir) / "missing.csv"

    with patch("src.expiry.REFERENCE_PATH", missing_path):

        try:
            estimate_storage_check_date(
                "두부", "2026-11-30", "냉장"
            )

            print("테스트 실패")

        except FileNotFoundError:
            print("테스트 성공")
            success_count += 1

        except Exception as e:
            print("테스트 실패:", type(e).__name__, e)


total = len(invalid_days) + 1

print("\n===== CSV 오류 테스트 결과 =====")
print(f"성공: {success_count}/{total}")
print(f"실패: {total - success_count}")