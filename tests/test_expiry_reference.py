import csv
from pathlib import Path

project_dir = Path(__file__).resolve().parent.parent

csv_path = (
    project_dir / "data" / "reference" / "expiry_reference.csv"
)

with csv_path.open(encoding="utf-8-sig", newline="") as file:

    reader = csv.reader(file)

    header = next(reader)
    rows = list(reader)

    print("열 개수:", len(header))
    print("데이터 행 개수:", len(rows))

    error_count = 0

    for line_no, row in enumerate(rows, start=2):

        if len(row) != len(header):
            print(
                f"{line_no}행 오류:",
                row[0] if row else "빈 행",
                f"열 개수 {len(row)}"
            )
            error_count += 1

    print("오류 행 개수:", error_count)

    if len(header) == 14 and error_count == 0:
        print("CSV 형식 검증 성공")
    else:
        print("CSV 형식 검증 실패")

normalization_path = (
    project_dir / "data" / "reference" / "normalization_rules.csv"
)

with normalization_path.open(encoding="utf-8-sig", newline="") as file:
    normalization_names = {
        row["standard_name"].strip()
        for row in csv.DictReader(file)
        if row["standard_name"].strip()
    }

with csv_path.open(encoding="utf-8-sig", newline="") as file:
    expiry_rows = list(csv.DictReader(file))

expiry_names = {
    row["ingredient_name"].strip()
    for row in expiry_rows
    if row["ingredient_name"].strip()
}

available_names = {
    row["ingredient_name"].strip()
    for row in expiry_rows
    if row["purchase_based_days"].strip()
}

missing_names = normalization_names - expiry_names
extra_names = expiry_names - normalization_names
unavailable_names = normalization_names - available_names

print("\n===== 식재료 목록 비교 =====")

print("정규화 대상 식재료:", len(normalization_names))
print("소비기한 CSV 식재료:", len(expiry_names))

print("\nCSV 미등록 식재료:", len(missing_names))
print(sorted(missing_names))

print("\n정규화 기준에 없는 식재료:", len(extra_names))
print(sorted(extra_names))

print("\n구매 기준 참고값 확보 식재료:",
      len(normalization_names & available_names))

print("\n구매 기준 참고값 미확보 식재료:",
      len(unavailable_names))
print(sorted(unavailable_names))