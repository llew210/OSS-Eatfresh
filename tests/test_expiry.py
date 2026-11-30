from src.expiry import estimate_storage_check_date

test_cases = [
    ("두부", "2026-11-30", "냉장", "2026-12-07"),
    ("계란", "2026-11-30", "냉장", "2026-12-21"),
    ("애호박", "2026-11-30", "냉장", "2026-12-04"),
    ("양파", "2026-11-30", "냉장", "2027-01-29"),
    ("양파", "2026-11-30", "실온", "2026-12-30"),
    ("당근", "2026-12-25", "냉장", "2027-01-08"),

    ("어묵", "2026-11-30", "냉장", None),
    ("햄", "2026-11-30", "냉장", None),
    ("단무지", "2026-11-30", "냉장", None),

    ("배추", "2026-11-30", "냉장", None),
    ("토마토", "2026-11-30", "실온", None),

    ("딸기", "2026-11-30", "냉장", None),
    ("라면", "2026-11-30", "실온", None),

    ("감자", "2026-11-30", "냉장", None),
    ("케첩", "2026-11-30", "냉장", None),
    ("두부", "2026-11-30", "냉동", None),

    ("사과", "2026-11-30", "냉장", None),
]

success_count = 0

for name, purchase_date, storage, expected in test_cases:

    result = estimate_storage_check_date(
        name, purchase_date, storage
    )

    print(f"\n식재료: {name}")
    print("구매일:", purchase_date)
    print("보관 방식:", storage)
    print("예상 결과:", expected)
    print("실제 결과:", result)

    if result == expected:
        print("테스트 성공")
        success_count += 1
    else:
        print("테스트 실패")

print("\n===== 최종 결과 =====")
print(f"성공: {success_count}/{len(test_cases)}")
print(f"실패: {len(test_cases) - success_count}")

print("\n===== 잘못된 입력 테스트 =====")

invalid_cases = [
    ("두부", "", "냉장"),
    ("두부", "2026-02-30", "냉장"),
    ("두부", "2026/11/30", "냉장"),
    ("두부", None, "냉장"),
    ("", "2026-11-30", "냉장"),
    ("두부", "2026-11-30", ""),
    (None, "2026-11-30", "냉장"),
    ("두부", "2026-11-30", "냉장고"),
    ("두부", "20261130", "냉장"),
    ("딸기", "", "냉장"),
]

invalid_success = 0

for name, purchase_date, storage in invalid_cases:

    print(f"\n입력값: {name}, {purchase_date}, {storage}")

    try:
        result = estimate_storage_check_date(
            name, purchase_date, storage
        )

        print("테스트 실패: 예외가 발생하지 않음")
        print("반환값:", result)

    except ValueError as e:
        print("테스트 성공")
        print("오류 내용:", e)
        invalid_success += 1

    except Exception as e:
        print("테스트 실패:", type(e).__name__, e)

print("\n===== 잘못된 입력 테스트 결과 =====")
print(f"성공: {invalid_success}/{len(invalid_cases)}")
print(f"실패: {len(invalid_cases) - invalid_success}")