import csv
import re
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

project_dir = Path(__file__).resolve().parent.parent

rules_path = project_dir / "data" / "reference" / "normalization_rules.csv"
package_path = project_dir / "data" / "reference" / "package_reference.csv"

def load_normalization_rules():
    rules = []

    with open(rules_path,"r",encoding = "utf-8-sig") as file:
        reader = csv.DictReader(file)

        for row in reader:
            rules.append(row)

    return rules

def load_package_reference():
    references = {}

    with open(package_path, "r", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)

        for row in reader:

            if row["status"] != "available":
                continue

            name = row["ingredient_name"]
            quantity = float(row["package_quantity"])
            unit = row["unit"]

            references[name] = {
                "quantity": quantity,
                "unit": unit
            }

    return references

def clean_name(name):
    name = name.lower()
    name = re.sub(r"[^가-힣a-z0-9]","",name)

    return name

def decompose_hangul(text):
    return unicodedata.normalize("NFD", text)

def calculate_name_similarity(text1, text2):

    cleaned_text1 = clean_name(text1)
    cleaned_text2 = clean_name(text2)

    if not cleaned_text1 or not cleaned_text2:
        return 0.0

    decomposed_text1 = decompose_hangul(cleaned_text1)
    decomposed_text2 = decompose_hangul(cleaned_text2)

    similarity = SequenceMatcher(
        None,
        decomposed_text1,
        decomposed_text2,
        autojunk=False
    ).ratio()

    return similarity

def find_best_keyword_match(product_name, keyword):

    cleaned_name = clean_name(product_name)
    cleaned_keyword = clean_name(keyword)

    result = {
        "matched_text": None,
        "similarity": 0.0
    }

    if not cleaned_name or not cleaned_keyword:
        return result

    window_size = len(cleaned_keyword)

    if len(cleaned_name) < window_size:

        result["matched_text"] = cleaned_name

        result["similarity"] = calculate_name_similarity(
            cleaned_name,
            cleaned_keyword
        )

        return result

    for i in range(len(cleaned_name) - window_size + 1):

        window = cleaned_name[i:i + window_size]

        similarity = calculate_name_similarity(
            window,
            cleaned_keyword
        )

        if similarity > result["similarity"]:

            result["matched_text"] = window
            result["similarity"] = similarity

    return result

def normalize_product_name(product_name,rules):

    cleaned_name = clean_name(product_name)

    short_keywords = {"파","김","밥","깨","햄"}

    excluded_keywords = {"파인애플", "양파링"}

    result = {
        "raw_product_name": product_name,
        "standard_name": None,
        "unit": None,
        "matched_keyword":None,
        "needs_review": True
    }

    if not cleaned_name:
        return result

    for rule in rules:
        keyword = clean_name(rule["keyword"])

        if cleaned_name == keyword:
            result["standard_name"] = rule["standard_name"]
            result["unit"] = rule["unit"]
            result["matched_keyword"] = rule["keyword"]
            result["needs_review"] = False

            return result

    for excluded in excluded_keywords:
        if excluded in cleaned_name:
            return result

    sorted_rules = sorted(
        rules,
        key=lambda rule: len(clean_name(rule["keyword"])),
        reverse=True
    )

    for rule in sorted_rules:
        keyword = clean_name(rule["keyword"])

        if not keyword:
            continue

        if keyword in short_keywords:
            continue

        if keyword in cleaned_name:
            result["standard_name"] = rule["standard_name"]
            result["unit"] = rule["unit"]
            result["matched_keyword"] = rule["keyword"]

            return result

    return result

def recommend_similar_names(
    product_name,
    rules,
    min_similarity=0.65,
    max_gap=0.10,
    max_candidates=3
):

    cleaned_name = clean_name(product_name)

    if not re.search(r"[가-힣]", cleaned_name):
        return []

    excluded_keywords = {"파인애플", "양파링"}

    for excluded in excluded_keywords:
        if excluded in cleaned_name:
            return []

    normalized = normalize_product_name(
        product_name, rules
    )

    if normalized["standard_name"] is not None:
        return []

    best_by_name = {}

    for rule in rules:

        keyword = rule["keyword"]
        standard_name = rule["standard_name"]

        if len(clean_name(keyword)) < 2:
            continue

        match = find_best_keyword_match(
            product_name,
            keyword
        )

        similarity = match["similarity"]

        if similarity < min_similarity:
            continue

        candidate = {
            "standard_name": standard_name,
            "unit": rule["unit"],
            "matched_keyword": keyword,
            "matched_text": match["matched_text"],
            "similarity": similarity,
            "needs_review": True
        }

        previous = best_by_name.get(standard_name)

        if (
            previous is None
            or similarity > previous["similarity"]
        ):
            best_by_name[standard_name] = candidate

    rankings = sorted(
        best_by_name.values(),
        key=lambda item: item["similarity"],
        reverse=True
    )

    if not rankings:
        return []

    best_similarity = rankings[0]["similarity"]

    candidates = []

    for item in rankings:

        if best_similarity - item["similarity"] <= max_gap:
            candidates.append(item)

    return candidates[:max_candidates]

def correct_spec_text(product_name):

    pattern = (
        r"(?<![a-zA-Z0-9.,])"
        r"([0-9OoIl]+(?:\.[0-9OoIl]+)?)"
        r"(\s*(?:[kK][gG]|[gG]|구|입|개))"
        r"(?![a-zA-Z0-9])"
    )

    translation = str.maketrans({
        "O": "0",
        "o": "0",
        "I": "1",
        "l": "1"
    })

    def replace_spec(match):

        number = match.group(1)
        unit = match.group(2)

        corrected_number = number.translate(translation)

        return corrected_number + unit

    return re.sub(pattern, replace_spec, product_name)

def recover_weight_spec(product_name):

    pattern = (
        r"(?<=[가-힣)])\s*"
        r"([0-9OoIl]{2,3})"
        r"[89]"
        r"(?:\s*[*x×]\s*(\d+))?"
        r"(?![a-zA-Z0-9.*×])"
    )

    translation = str.maketrans({
        "O": "0",
        "o": "0",
        "I": "1",
        "l": "1"
    })

    matches = list(re.finditer(pattern, product_name))

    if len(matches) != 1:
        return None

    match = matches[0]

    quantity = int(
        match.group(1).translate(translation)
    )

    multiplier = int(match.group(2) or 1)

    if quantity <= 0 or multiplier <= 0:
        return None

    return {
        "spec_quantity": quantity * multiplier,
        "spec_unit": "g",
        "spec_status": "valid",
        "spec_corrected": True
    }

def extract_product_spec(product_name):
    name =  correct_spec_text(product_name).lower()

    result = {
        "spec_quantity":None,
        "spec_unit":None,
        "spec_status": "missing"
    }

    pattern = r"(?<![\d.])(?<!\d,)(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)\s*(kg|g|구|입|개)(?:\s*[*x×]\s*(\d+))?"

    matches = list(re.finditer(pattern,name))

    if len(matches) == 0:
        return result

    if len(matches) > 1:
        result["spec_status"] = "ambiguous"
        return result

    match = matches[0]

    remaining_text = name[match.end():]

    if re.match(r"\s*[*x×]",remaining_text):
        result["spec_status"] = "ambiguous"
        return result

    quantity = float(match.group(1).replace(",",""))
    unit = match.group(2)
    multiplier = int(match.group(3) or 1)

    if quantity <=0 or multiplier <= 0:
        result["spec_status"] = "invalid"
        return result

    if unit == "kg":
        quantity *= 1000
        unit = "g"

    elif unit in {"구","입","개"}:
        unit = "개"

    quantity *= multiplier

    result["spec_quantity"] = quantity
    result["spec_unit"] = unit
    result["spec_status"] = "valid"

    return result

def resolve_product_spec(product_name, spec_candidates=None):

    if spec_candidates is None:
        spec_candidates = []

    texts = [product_name] + spec_candidates

    valid_specs = set()
    invalid_found = False
    ambiguous_found = False

    for text in texts:

        spec = extract_product_spec(text)

        status = spec["spec_status"]

        if status == "valid":

            valid_specs.add((
                spec["spec_quantity"],
                spec["spec_unit"]
            ))

        elif status == "invalid":
            invalid_found = True

        elif status == "ambiguous":
            ambiguous_found = True

    result = {
        "spec_quantity": None,
        "spec_unit": None,
        "spec_status": "missing"
    }

    if ambiguous_found or len(valid_specs) > 1:

        result["spec_status"] = "ambiguous"
        return result

    if invalid_found:

        result["spec_status"] = "invalid"
        return result

    if len(valid_specs) == 1:

        quantity, unit = next(iter(valid_specs))

        result["spec_quantity"] = quantity
        result["spec_unit"] = unit
        result["spec_status"] = "valid"

    return result

def resolve_all_product_specs(product, standard_unit=None):

    product_name = product["product_name"]

    name_candidates = product.get("name_candidates", [])

    spec_candidates = product.get("spec_candidates", [])

    all_candidates = name_candidates + spec_candidates

    spec = resolve_product_spec(
        product_name,
        all_candidates
    )

    if spec["spec_status"] != "missing":
        return spec

    if standard_unit != "g":
        return spec

    recovered_specs = set()

    for text in [product_name] + all_candidates:

        recovered = recover_weight_spec(text)

        if recovered is not None:

            recovered_specs.add(
                recovered["spec_quantity"]
            )

    if len(recovered_specs) > 1:

        spec["spec_status"] = "ambiguous"

        return spec

    if len(recovered_specs) == 1:

        spec["spec_quantity"] = next(
            iter(recovered_specs)
        )

        spec["spec_unit"] = "g"
        spec["spec_status"] = "valid"
        spec["spec_corrected"] = True

    return spec

def normalize_quantity(standard_name, standard_unit, purchase_quantity,spec):

    result = {
        "quantity":None,
        "unit": standard_unit,
        "needs_review": True,
        "quantity_basis": "unknown"
    }

    if standard_name is None or standard_unit is None:
        return result

    if purchase_quantity is None or purchase_quantity <= 0:
        return result

    spec_quantity = spec["spec_quantity"]
    spec_unit = spec["spec_unit"]
    spec_status = spec["spec_status"]

    if spec_status in {"ambiguous","invalid"}:
        return result

    if spec_quantity is not None:

        if spec_unit != standard_unit:
            return result

        if spec_quantity <= 0:
            return result

        result["quantity"] = spec_quantity * purchase_quantity

        result["needs_review"] = spec.get(
            "spec_corrected", False
        )

        result["quantity_basis"] = "ocr_spec"

        return result

    if spec_status == "missing":

        references = load_package_reference()

        reference = references.get(standard_name)

        if reference is not None:

            if reference["unit"] == standard_unit:

                result["quantity"] = (
                    reference["quantity"] * purchase_quantity
                )

                result["needs_review"] = True
                result["quantity_basis"] = "package_reference"

                return result
    
    package_items = {
        "콜라", "라면", "컵라면", "김"
    }

    convertible_package_items = {
        "감자", "양파", "파", "당근",
        "토마토", "어묵", "우엉"
    }

    if spec_status == "missing":

        if (
            standard_unit == "개"
            and standard_name in package_items
        ) or (
            standard_unit == "g"
            and standard_name in convertible_package_items
        ):
            result["quantity"] = purchase_quantity
            result["unit"] = "개"
            result["quantity_basis"] = "purchase_count"
            result["needs_review"] = True

            return result

    return result

def normalize_product(product,rules):

    product_name = product["product_name"]
    purchase_quantity = product["quantity"]

    name_result = normalize_product_name(
        product_name,rules
    )

    spec = resolve_all_product_specs(
        product,
        name_result["unit"]
    )

    quantity_result = normalize_quantity(
        name_result["standard_name"],
        name_result["unit"],
        purchase_quantity,
        spec
    )

    needs_review = (
        product.get("needs_review",False)
        or name_result["needs_review"]
        or quantity_result["needs_review"]
    )

    result = {
        "raw_product_name": product.get(
            "raw_product_name",product_name
        ),
        "product_name": product_name,
        "standard_name": name_result["standard_name"],
        "unit": quantity_result["unit"],
        "purchase_quantity":purchase_quantity,
        "spec_candidates": product.get("spec_candidates",[]),
        "spec_quantity":spec["spec_quantity"],
        "spec_unit":spec["spec_unit"],
        "spec_status":spec["spec_status"],
        "quantity": quantity_result["quantity"],
        "quantity_basis": quantity_result["quantity_basis"],
        "matched_keyword":name_result["matched_keyword"],
        "name_confidence":product.get("name_confidence"),
        "name_candidates": product.get("name_candidates",[]),
        "needs_review": needs_review
    }

    return result


def normalize_candidates(product, rules):

    candidates = []
    seen = {product["product_name"]}

    for candidate in product.get("name_candidates", []):

        if not candidate.strip() or candidate in seen:
            continue

        seen.add(candidate)

        candidate_product = {
            **product,
            "raw_product_name": candidate,
            "product_name": candidate,
            "name_candidates": product.get("name_candidates", []),
            "spec_candidates": [
                product["product_name"]
            ] + product.get("spec_candidates", [])
        }

        result = normalize_product(candidate_product, rules)

        candidates.append({
            "raw_product_name": candidate,
            "standard_name": result["standard_name"],
            "quantity": result["quantity"],
            "quantity_basis": result["quantity_basis"],
            "unit": result["unit"]
        })

    return candidates

def recommend_product_candidates(
    product,
    rules,
    min_similarity=0.65,
    max_gap=0.10,
    max_candidates=3
):

    product_name = product["product_name"]

    normalized = normalize_product_name(
        product_name,
        rules
    )

    if normalized["standard_name"] is not None:
        return []

    names = [product_name] + product.get(
        "name_candidates", []
    )

    seen = set()
    best_by_name = {}

    for name in names:

        cleaned = clean_name(name)

        if not cleaned or cleaned in seen:
            continue

        seen.add(cleaned)

        candidates = recommend_similar_names(
            name,
            rules,
            min_similarity=min_similarity,
            max_gap=1.0,
            max_candidates=len(rules)
        )

        for candidate in candidates:

            standard_name = candidate["standard_name"]

            candidate["source_product_name"] = name

            previous = best_by_name.get(standard_name)

            if (
                previous is None
                or candidate["similarity"] > previous["similarity"]
            ):
                best_by_name[standard_name] = candidate

    rankings = sorted(
        best_by_name.values(),
        key=lambda item: item["similarity"],
        reverse=True
    )

    if not rankings:
        return []

    best_similarity = rankings[0]["similarity"]

    candidates = []

    for item in rankings:

        if best_similarity - item["similarity"] <= max_gap + 1e-9:
            candidates.append(item)

    candidates = candidates[:max_candidates]

    purchase_quantity = product.get("quantity")

    for candidate in candidates:

        spec = resolve_all_product_specs(
            product,
            candidate["unit"]
        )

        quantity_result = normalize_quantity(
            candidate["standard_name"],
            candidate["unit"],
            purchase_quantity,
            spec
        )

        candidate["quantity"] = quantity_result["quantity"]
        candidate["unit"] = quantity_result["unit"]
        candidate["quantity_basis"] = quantity_result["quantity_basis"]
        candidate["needs_review"] = True

    return candidates

def normalize_manual_name(
    name,
    rules,
    min_similarity=0.65,
    max_gap=0.10,
    max_candidates=3
):

    input_name = name.strip()
    cleaned_name = clean_name(input_name)

    result = {
        "input_name": input_name,
        "standard_name": None,
        "match_type": "unmatched",
        "candidates": [],
        "needs_review": False
    }

    if not cleaned_name:
        result["match_type"] = "invalid"
        return result

    for rule in rules:

        keyword = clean_name(rule["keyword"])

        if cleaned_name == keyword:

            result["standard_name"] = rule["standard_name"]
            result["match_type"] = "exact"

            return result

    excluded_keywords = {"파인애플", "양파링"}

    for excluded in excluded_keywords:

        if excluded in cleaned_name:
            return result

    best_by_name = {}

    for rule in rules:

        keyword = clean_name(rule["keyword"])

        if len(keyword) < 2:
            continue

        standard_name = rule["standard_name"]

        if keyword in cleaned_name:

            match_type = "partial"
            matched_text = keyword
            similarity = 1.0

        else:

            match = find_best_keyword_match(
                input_name,
                rule["keyword"]
            )

            similarity = match["similarity"]
            matched_text = match["matched_text"]
            match_type = "similar"

        if similarity < min_similarity:
            continue

        candidate = {
            "standard_name": standard_name,
            "matched_keyword": rule["keyword"],
            "matched_text": matched_text,
            "match_type": match_type,
            "similarity": similarity,
            "needs_review": True
        }

        previous = best_by_name.get(standard_name)

        if (
            previous is None
            or similarity > previous["similarity"]
            or (
                similarity == previous["similarity"]
                and match_type == "partial"
                and previous["match_type"] != "partial"
            )
        ):
            best_by_name[standard_name] = candidate

    rankings = sorted(
        best_by_name.values(),
        key=lambda item: (
            item["similarity"],
            item["match_type"] == "partial"
        ),
        reverse=True
    )

    if not rankings:
        return result

    best_similarity = rankings[0]["similarity"]

    candidates = []

    for item in rankings:

        if best_similarity - item["similarity"] <= max_gap + 1e-9:
            candidates.append(item)

    result["candidates"] = candidates[:max_candidates]

    if result["candidates"]:
        result["match_type"] = "recommended"
        result["needs_review"] = True

    return result

if __name__ == "__main__":
    rules = load_normalization_rules()

    print("정규화 규칙 개수:", len(rules))

    test_products = [
        ("목우촌) 불고기햄300g", 2),
        ("@숲속의계란왕 15구", 2),
        ("CJ 명가김밥김20G", 2),
        ("안심부산어묵사각200g*2",1),
        ("짜파게티 범벅",3),
        ("대림생칼국수 800g",1),
        ("국내산잡곡]찹쌀 1kg",1),
        ("찹쌀 1.5kg",2),
        ("진라면 5입",2),
        ("애호박",1),
        ("딸기",1),
        ("펩시콜라",3),
        ("김밥박사120g+90g",1),
        ("두부300g", None),
        ("파인애플",1),
        ("양파링",1),
        ("대파300g",2),
        ("파",1),
        ("김",1),
        ("안심부산어묵사각200g*2 10",1),
        ("어묵 200 g * 2",1),
        ("어묵200g x 2",1),
        ("어묵200g × 2",1),
        ("두부 300 g",2),
        ("진라면 5 입",2),
        ("두부",1),
        ("진라면 5입+2입",1),
        ("짜파게티 범벅 3입+2입",2),
        ("어묵200g+100g",1),
        ("두부300g,200g",2),
        ("펩시콜라",3),
        ("진라면",2),
        ("진라면 5입",2),
        ("찹쌀 1.5kg",2),
        ("찹쌀 1,000g",1),
        ("찹쌀 1,500g",2),
        ("찹쌀 1,500.5g",1),
        ("어묵200g*2*3",1),
        ("어묵200g x 2 x 3",1),
        ("두부0g",1),
        ("어묵200g*0",1),
        ("계란0구",1),
        ("진라면0입",2),
        ("찹쌀 1.5 kg",2),
    ]

    for product, purchase_quantity in test_products:

        ocr_product = {
            "raw_product_name": product,
            "product_name": product,
            "quantity": purchase_quantity,
            "name_confidence": 0.95,
            "name_candidates": [product],
            "needs_review": False
        }

        result = normalize_product(ocr_product,rules)

        print("원본:",result["raw_product_name"])
        print("표준 식재료명:",result["standard_name"])
        print("표준 단위:",result["unit"])
        print("OCR 구매 수량:",result["purchase_quantity"])
        print("상품 규격 수량:",result["spec_quantity"])
        print("상품 규격 단위:",result["spec_unit"])
        print("규격 추출 상태:",result["spec_status"])
        print("최종 수량:",result["quantity"])
        print("매칭 키워드:", result["matched_keyword"])
        print("최종 확인 필요:",result["needs_review"])
        print()

    print("-----needs_review 테스트")

    review_test_rules = [
        {
            "keyword": "두부300g",
            "standard_name": "두부",
            "unit":"g"
        }
    ]

    for ocr_review in [False,True]:

        test_product = {
            "raw_product_name": "두부300g",
            "product_name": "두부300g",
            "quantity": 2,
            "name_candidates":["두부300g"],
            "needs_review": ocr_review
        }

        result = normalize_product(
            test_product,
            review_test_rules
        )

        print("OCR 확인 필요:",ocr_review)
        print("표준 식재료명:",result["standard_name"])
        print("최종 수량:",result["quantity"])
        print("최종 확인 필요:", result["needs_review"])
        print()