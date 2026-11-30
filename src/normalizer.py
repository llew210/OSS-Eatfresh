import csv
import re
from pathlib import Path

project_dir = Path(__file__).resolve().parent.parent

rules_path = project_dir / "data" / "reference" / "normalization_rules.csv"

def load_normalization_rules():
    rules = []

    with open(rules_path,"r",encoding = "utf-8-sig") as file:
        reader = csv.DictReader(file)

        for row in reader:
            rules.append(row)

    return rules

def clean_name(name):
    name = name.lower()
    name = re.sub(r"[^가-힣a-z0-9]","",name)

    return name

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

def extract_product_spec(product_name):
    name = product_name.lower()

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

def normalize_quantity(standard_name, standard_unit, purchase_quantity,spec):

    result = {
        "quantity":None,
        "needs_review": True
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
        result["needs_review"] = False

        return result
    
    package_items = {"콜라","라면","컵라면"}

    if spec_status == "missing" and standard_unit == "개" and standard_name in package_items:
        result["quantity"] = purchase_quantity

        return result

    return result

def normalize_product(product,rules):

    product_name = product["product_name"]
    purchase_quantity = product["quantity"]

    name_result = normalize_product_name(
        product_name,rules
    )

    spec = extract_product_spec(product_name)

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
        "unit": name_result["unit"],
        "purchase_quantity":purchase_quantity,
        "spec_quantity":spec["spec_quantity"],
        "spec_unit":spec["spec_unit"],
        "spec_status":spec["spec_status"],
        "quantity": quantity_result["quantity"],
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
            "name_candidates": []
        }

        result = normalize_product(candidate_product, rules)

        candidates.append({
            "raw_product_name": candidate,
            "standard_name": result["standard_name"],
            "quantity": result["quantity"],
            "unit": result["unit"]
        })

    return candidates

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