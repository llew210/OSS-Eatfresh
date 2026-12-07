import json
import math
import os
import re
import uuid
from datetime import date, timedelta

from flask import (Flask, abort, flash, redirect, render_template, request,
                   send_from_directory, url_for)

from src import recipes  # 김서현 님 코드: import해도 실행되는 부분이 없어 바로 사용 가능
from src.receipt_service import process_receipt
from src.expiry import estimate_storage_check_date

from src.normalizer import (
    load_normalization_rules,
    normalize_manual_name
)
from flask import jsonify
from src.ingredients import get_ingredients, save_ingredients, update_quantity, delete_ingredient
from src import cooking

app = Flask(__name__)
app.secret_key = "dev-key"  # flash 메시지에 필요 (나중에 .env로 이동)
# Flask - secret_key
# -> Flask가 flash 메세지를 브라우저 쿠키에 잠깐 담아 두는데, 이 때 쿠키가 변조되지 않았는지 확인하려고 이 키로 서명함
# flash()를 호출하려면 secret key가 필요함
# 인터넷에 실제로 배포하려면 .env로 옮겨야 하지만 로컬 서버에서 사용할 것이므로 "dev-key" 그대로 둬도 됨.

# ------------------------------------------------------------
# 영수증 업로드 설정
#   사진은 이 컴퓨터의 uploads/ 폴더에만 저장하고, 외부로 보내지 않는다.
#   (uploads/*는 .gitignore에 등록되어 있음)
# ------------------------------------------------------------
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024  # 10MB 초과 업로드(요청)를 Flask가 413 에러로 거절 -> 사진 용량이 너무 크면 서버가 느려질 수 있음 (안전장치)
UPLOAD_DIR = os.path.join(app.root_path, "uploads") # 사진을 저장할 'upload/' 경로
ALLOWED_EXT = {".jpg", ".jpeg", ".png", ".webp"} # 허용하는 확장자 -> OCR이 읽을 수 있는 형식만 받음
IMAGE_NAME_RE = re.compile(r"^[0-9a-f]{32}\.(jpg|jpeg|png|webp)$")

CONFIDENCE_THRESHOLD = 0.75  # 신뢰도 75% 이하로 읽힌 품목은 사용자에게 다시 확인받는다
UNITS = ("g", "개")
# 재료의 보관 방식은 사용자에게 묻지 않는다. (이 프로젝트의 보관 방식 = 레시피로 만든 완성 요리의 냉장/냉동)
# schema.sql의 storage 컬럼이 NOT NULL이라 임시로 기본값만 넣는다. => 컬럼 정리 후 삭제
DEFAULT_STORAGE = "냉장"


# ------------------------------------------------------------
# 더미 데이터 1: DB 행 (db/schema.sql의 컬럼 이름을 그대로 사용)
#   나중에 ingredients.list_all() 결과(src/ingredients.py)로 교체
#   날짜는 "오늘 기준"으로 만들어서, 언제 실행해도 D-day가 의미 있게 나옴
# ------------------------------------------------------------
def _day(n):
    return (date.today() + timedelta(days=n)).isoformat()

# 나중에 SQLite에서 꺼낸 실제 재료 목록 입력 + '_day()'함수 삭제
# 저장된 재료를 전부 꺼내서 app.py가 쓰는 모양으로 돌려주는 함수 추가하기(src/ingredients.py) => SQLite 결과를 튜플로 주면 안되고 dict(row) 형태로 줘야 함
DUMMY_INGREDIENTS = [
    {"id": 1, "name": "파",   "quantity": 1,   "unit": "개", "storage": "냉장", "purchase_date": _day(-3), "expiry_date": _day(1)},
    {"id": 2, "name": "두부", "quantity": 1,   "unit": "개", "storage": "냉장", "purchase_date": _day(-3), "expiry_date": _day(2)},
    {"id": 3, "name": "양파", "quantity": 2,   "unit": "개", "storage": "냉장", "purchase_date": _day(-5), "expiry_date": _day(3)},
    {"id": 4, "name": "배추", "quantity": 300, "unit": "g",  "storage": "냉장", "purchase_date": _day(-2), "expiry_date": _day(7)},
    {"id": 5, "name": "계란", "quantity": 10,  "unit": "개", "storage": "냉장", "purchase_date": _day(-2), "expiry_date": _day(14)},
]

# ------------------------------------------------------------
# 더미 데이터 2: OCR 결과 (src/ocr.py의 rows와 같은 모양, 글자만 남김)
#   "한 줄 = 글자 조각들의 리스트". 영수증 화면을 만들 때 사용
# ------------------------------------------------------------
# 나중에 업로드된 영수증에서 읽은 실제 결과 입력
DUMMY_OCR_ROWS = [
    ["2026-11-18", "14:02"],
    ["두부", "1", "2,500"],
    ["양파", "2", "3,000"],
    ["계란", "10", "5,980"],
]


# ------------------------------------------------------------
# 임시 도우미 함수 (src/expiry.py => 소비기한 남은 일수 계산 함수, 임박 재료 선정 함수, )
# ------------------------------------------------------------
#유통기한까지 남은 일수 계산
def with_d_day(rows):
    """소비기한까지 남은 일수를 계산한다."""
    today = date.today()
    result = []

    for r in rows:

        expiry_date = r.get("expiry_date")

        if not expiry_date:
            d_day = None

        else:
            d_day = (
                date.fromisoformat(expiry_date) - today
            ).days

        result.append({**r, "d_day": d_day})

    return result


#임박한 재료 선정 함수
def get_expiring_soon(rows, days=3):
    """소비기한이 확인된 임박 재료를 반환한다."""

    soon = [
        r for r in with_d_day(rows)
        if r["d_day"] is not None
        and 0 <= r["d_day"] <= days
    ]

    return sorted(soon, key=lambda r: r["d_day"])


#DB 행을 추천 함수 입력으로 바꾸고, 화면용 충족률과 부족 재료를 붙임 => ??
def build_recommendations(rows):
    my_items = [r["name"] for r in rows]

    urgent_days = {}
    for r in get_expiring_soon(rows):
        name = r["name"]
        if name not in urgent_days or r["d_day"] < urgent_days[name]:
            urgent_days[name] = r["d_day"]

    result = []
    for r in recipes.recommend(urgent_days, my_items):
        missing = [n for n in recipes.get_names(r)
                   if n not in recipes.basic_items and n not in my_items]
        result.append({
            "name": r["name"],
            "match_rate": recipes.have_rate(r, my_items),
            "missing": missing,
        })
    return result


# ------------------------------------------------------------
# 임시 함수 1: 소비기한 추정 (src/expiry.py가 완성되면 그쪽 함수로 교체)
#   ※ 아래 일수는 화면 시연용 '임시 값'이다. 출처가 확인된 값이 아니므로
#      실제 값은 data/reference/expiry_reference.csv(출처 포함)로 대체해야 한다.
#   교체할 때는 함수 이름/인자(name, purchase_date)만 맞추면 된다.
# ------------------------------------------------------------

# 황은별 - 소비기한 참고값 반환 함수
def estimate_expiry_date(name, purchase_date):

    return estimate_storage_check_date(
        name,
        purchase_date,
        DEFAULT_STORAGE
    )

# ------------------------------------------------------------
# 임시 함수 2: OCR 실행 (src/receipt_ocr.py를 함수로 바꾸면 교체)
#   지금 receipt_ocr.py는 import하면 바로 실행되는 스크립트라 가져다 쓸 수 없다.
#   analyze_receipt(image_path)가 아래와 같은 모양의 dict를 돌려주게 만들면 된다.
#   (receipt_ocr.py의 receipt_data와 같은 키)
# 바뀐 점: 영수증 OCR 및 식재료 정규화 실행
# src/receipt_service.py의 process_receipt() 호출
# ------------------------------------------------------------

# 황은별 - OCR 함수 호출
def run_ocr(image_path):
    return process_receipt(image_path)


# ------------------------------------------------------------
# 임시 함수 3: 재료 저장 (src/ingredients.py가 완성되면 SQLite INSERT로 교체)
#   지금은 DUMMY_INGREDIENTS(메모리)에 추가한다. 서버를 다시 켜면 사라진다.
# ------------------------------------------------------------

# 기능을 통합할 때 함수만 바꾸면 안됨. (홈 화면은 아직 더미 데이터를 읽기 때문)
# => home()이 src/ingredients.py의 ingredients.list_all() 함수로 재료를 읽고 SQLite INSERT로 교체

# ------------------------------------------------------------
# 영수증 화면 도우미
# ------------------------------------------------------------
BLANK_ITEM = {
    "name": "",
    "quantity": None,
    "unit": "개",
    "expiry_date": "",
    "low_confidence": False,
    "confirmed": False,
    "confidence_pct": None,
    "candidates": [],
    "raw_product_name":"",
    "quantity_basis": "unknown"
    }

def build_review_candidates(product):
    candidates = []

    # 기존 OCR 정규화 후보
    for candidate in product.get("normalized_candidates", []):
        candidates.append({
            "raw_product_name": candidate.get("raw_product_name", ""),
            "standard_name": candidate.get("standard_name"),
            "quantity": candidate.get("quantity"),
            "quantity_basis": candidate.get("quantity_basis", "unknown"),
            "unit": candidate.get("unit"),
            "similarity": None,
            "candidate_type": "ocr"
        })

    # 유사도 기반 식재료 추천 후보
    for candidate in product.get("similar_name_candidates", []):
        candidates.append({
            "raw_product_name": candidate.get("source_product_name", ""),
            "standard_name": candidate.get("standard_name"),
            "quantity": candidate.get("quantity"),
            "quantity_basis": candidate.get("quantity_basis", "unknown"),
            "unit": candidate.get("unit"),
            "similarity": candidate.get("similarity"),
            "candidate_type": "similar"
        })

    return candidates


def ocr_product_to_item(product):
    name = product.get("standard_name") or ""
    ocr_name = product.get("product_name") or ""
    conf = product.get("name_confidence") or 0.0

    quantity = product.get("quantity")
    quantity_basis = product.get("quantity_basis", "unknown")
    unit = product.get("unit") or "개"

    candidates = build_review_candidates(product)
    auto_filled = False

    # 기존 정규화에 실패한 경우 추천 후보 자동 입력
    if not name:
        similar_candidates = [
            c for c in candidates
            if c["candidate_type"] == "similar"
            and c["standard_name"]
            and c["similarity"] is not None
            and c["similarity"] >= 0.65
        ]

        if similar_candidates:
            best = max(
                similar_candidates,
                key=lambda c: c["similarity"]
            )

            name = best["standard_name"]
            quantity = best["quantity"]
            quantity_basis = best["quantity_basis"]
            unit = best["unit"] or "개"
            auto_filled = True

    return {
        **BLANK_ITEM,
        "name": name,
        "quantity": quantity,
        "quantity_basis": quantity_basis,
        "unit": unit,
        "raw_product_name": product.get("raw_product_name") or ocr_name,
        "low_confidence": (
            auto_filled
            or conf <= CONFIDENCE_THRESHOLD
            or not ocr_name.strip()
            or quantity_basis == "package_reference"
            or product.get("needs_review", False)
        ),
        "confirmed": False,
        "confidence_pct": round(conf * 100),
        "candidates": candidates,
    }



def form_to_item(form_row): #위 함수의 반대 : 저장하려고 하는 한 줄(품목 - 수량 - 단위 - 소비기한)을 다시 화면용 dict로 반환하여 사용자가 입력한 내용을 다시 확인할 수 있도록 함
    """저장 요청의 한 줄을 확인 화면에서 쓰는 모양으로 되돌린다(검증 실패로 다시 보여줄 때)."""
    conf = form_row["conf"]
    quantity_basis = form_row.get("quantity_basis") or "unknown"

    return {
        **BLANK_ITEM,
        "name": form_row["name"],
        "quantity": form_row["quantity"] or None,
        "unit": form_row["unit"] or "개",
        "expiry_date": form_row["expiry_date"],
        "quantity_basis": quantity_basis,
        "low_confidence": (
            form_row["low"] == "1"
            or quantity_basis == "package_reference"
        ),
        "confirmed": form_row["confirmed"] == "1",
        "confidence_pct": int(conf) if conf.isdigit() else None,
        "raw_product_name": form_row.get("raw_product_name", ""),
    }


def read_form_rows(form): # ??
    """같은 이름으로 여러 번 들어온 입력값을 '한 줄 = dict' 목록으로 묶는다."""
    keys = [
    "name", "quantity", "unit", "expiry_date",
    "low", "confirmed", "conf", "raw_product_name",
    "quantity_basis"
    ]
    columns = {k: form.getlist(k) for k in keys}
    rows = []
    for i in range(len(columns["name"])):
        rows.append({k: (columns[k][i].strip() if i < len(columns[k]) else "") for k in keys})
    return rows


def is_iso_date(text): #date.fromisoformat()이 ValueError를 내는지 확인하여 제대로 날짜가 입력되었는지 확인함
    try:
        date.fromisoformat(text)
        return True
    except ValueError:
        return False


def valid_image_name(name): #업로드된 사진이 'IMAGE_NAME_RE'로 지정된 확장자인지, 'upload/' 에 실제 파일이 있는지를 확인하고 이름을 돌려줌
    if name and IMAGE_NAME_RE.match(name) and os.path.isfile(os.path.join(UPLOAD_DIR, name)):
        return name
    return None


def ocr_result_path(image):  # OCR 결과를 임시 보관하는 파일 (uploads/ 는 .gitignore 대상)
    return os.path.join(UPLOAD_DIR, image + ".json")


def render_review(items, purchase_date, image): #식재료 등록 화면을 만드는 호출을 한 곳에 모음 (render_template => receipt_review.html )
    return render_template("receipt_review.html", items=items,
                           purchase_date=purchase_date or "", image=image,
                           blank_item=BLANK_ITEM)


@app.route("/")
def home():
    return render_template(
        "home.html",
        expiring=get_expiring_soon(get_ingredients()),
    )


# ------------------------------------------------------------
# 영수증 등록: 1) 사진 선택 -> 2) 인식 결과 확인/수정 -> 3) 저장
# ------------------------------------------------------------
@app.route("/receipt")
def receipt():
    return render_template("receipt_upload.html") #기존에 '식재료 등록 화면'을 임시 화면'placeholder.html'에서 'receipt_upload.html'로 바꿈


@app.route("/receipt/analyze", methods=["POST"]) #업로드된 사진을 분석하는 화면(라우트)
def receipt_analyze():
    file = request.files.get("receipt") #파일을 받음. 만약 파일이 없으면 flash 메세지를 띄우고 다시 업로드 화면으로 돌려보냄
    if not file or not file.filename:
        flash("영수증 사진을 선택해 주세요.")
        return redirect(url_for("receipt"))

    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in ALLOWED_EXT: #업로드된 파일이 지정된 확장자인지 확인
        flash("jpg, png, webp 형식의 사진만 올릴 수 있어요.")
        return redirect(url_for("receipt"))

    os.makedirs(UPLOAD_DIR, exist_ok=True)
    filename = uuid.uuid4().hex + ext #file 이름을 새로 만듦. -> 원본 이름으로 인해 덮어쓰기, 경로 문제 생기지 않도록 방지
    file.save(os.path.join(UPLOAD_DIR, filename)) #file 저장하고 ocr 함수, 정규화 함수 호출

    result = run_ocr(os.path.join(UPLOAD_DIR, filename))
    items = [ocr_product_to_item(p) for p in result["products"]]
    if not result["purchase_date"]: #구매일이 없으면 flash 메세지로 안내
        flash("영수증에서 구매일을 읽지 못했어요. 구매일을 직접 입력해 주세요.")

    # PRG: 결과를 저장해 두고 GET 주소로 이동 -> 새로고침해도 OCR을 다시 하지 않음
    with open(ocr_result_path(filename), "w", encoding="utf-8") as f:
        json.dump({"items": items, "purchase_date": result["purchase_date"]}, f, ensure_ascii=False)
    return redirect(url_for("receipt_review", image=filename))


@app.route("/receipt/review/<image>")
def receipt_review(image):
    if not valid_image_name(image) or not os.path.isfile(ocr_result_path(image)):
        flash("인식 결과를 찾을 수 없어요. 이미 등록했다면 냉장고에서 확인해 주세요.")
        return redirect(url_for("receipt"))

    with open(ocr_result_path(image), encoding="utf-8") as f:
        data = json.load(f)
    return render_review(data["items"], data["purchase_date"], image)

@app.route("/receipt/manual") #OCR없이 빈 목록과 오늘 날짜로 확인 화면을 설계함
#'OCR'이 불명확하면 직접 입력' 요구사항의 대안 경로 - ??
def receipt_manual():
    """영수증 없이 직접 입력(OCR을 쓰지 않는 대안 경로)."""
    return render_review([], date.today().isoformat(), None)

@app.route("/api/normalize-name", methods=["POST"])
def normalize_name_api():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "error": "잘못된 요청 형식입니다."
        }), 400

    name = data.get("name")

    if not isinstance(name, str):
        return jsonify({
            "error": "식재료명을 입력해 주세요."
        }), 400

    rules = load_normalization_rules()

    result = normalize_manual_name(name, rules)

    return jsonify(result)


@app.route("/receipt/image/<filename>")
def receipt_image(filename):
    if not IMAGE_NAME_RE.match(filename):
        abort(404)
    return send_from_directory(UPLOAD_DIR, filename)


@app.route("/receipt/save", methods=["POST"])
def receipt_save():
    purchase_date = request.form.get("purchase_date", "").strip()
    image = valid_image_name(request.form.get("image", ""))
    rows = read_form_rows(request.form)

    errors = []
    if not is_iso_date(purchase_date):
        errors.append("구매일을 입력해 주세요.")

    clean = []
    for n, row in enumerate(rows, start=1):
        if not row["name"] and not row["quantity"]:
            continue  # 비어 있는 줄은 무시
        if not row["name"]:
            errors.append(f"{n}번째 품목의 재료명을 입력해 주세요.")
            continue
        try:
            qty = float(row["quantity"])
            if not math.isfinite(qty) or qty <= 0:
                raise ValueError
        except ValueError:
            errors.append(f"'{row['name']}'의 수량을 0보다 큰 숫자로 입력해 주세요.")
            continue
        if row["unit"] not in UNITS:
            errors.append(f"'{row['name']}'의 단위가 올바르지 않아요.")
            continue
        if row["expiry_date"] and not is_iso_date(row["expiry_date"]):
            errors.append(f"'{row['name']}'의 소비기한 형식이 올바르지 않아요.")
            continue
        if row["confirmed"] != "1":
            if row["quantity_basis"] == "package_reference":
                errors.append(
                    f"'{row['name']}'은(는) 기본 규격으로 추정된 수량이므로 확인이 필요해요."
                )
                continue

            if row["low"] == "1":
                errors.append(
                    f"'{row['name']}'은(는) 인식 신뢰도가 낮아 확인이 필요해요."
                )
                continue

        clean.append({
            "name": row["name"],
            "quantity": int(qty) if qty == int(qty) else qty,
            "unit": row["unit"],
            "storage": DEFAULT_STORAGE,
            "expiry_date": row["expiry_date"],   # 비어 있으면 아래에서 추정
        })

    if not clean and not errors:
        errors.append("등록할 재료가 없어요. 품목을 하나 이상 입력해 주세요.")

    if errors:
        for message in errors:
            flash(message)
        return render_review([form_to_item(r) for r in rows], purchase_date, image)

    # 소비기한을 입력하지 않은 품목은 추정값으로 채운다
    # 소비기한을 입력하지 않은 품목은 추정값으로 채운다
    estimated = 0

    for item in clean:
        if not item["expiry_date"]:
            item["expiry_date"] = estimate_expiry_date(
                item["name"], purchase_date
            )

            if item["expiry_date"] is not None:
                estimated += 1

        item["purchase_date"] = purchase_date

    save_ingredients(clean)

    # 영수증 사진은 개인정보가 있을 수 있으므로 저장이 끝나면 지운다
    if image:
        for path in (os.path.join(UPLOAD_DIR, image), ocr_result_path(image)):
            try:
                os.remove(path)
            except OSError:
                pass

    message = f"재료 {len(clean)}개를 등록했어요."
    if estimated:
        message += f" (소비기한 자동 추정 {estimated}개)"
    flash(message)
    # 저장에 성공했으니 어떤 임시 저장을 지울지 알려 줌
    return redirect(url_for("home", clear_draft=image or "manual"))


@app.errorhandler(413)
def too_large(_error):
    flash("사진 용량이 너무 커요. 10MB 이하의 사진을 올려 주세요.")
    return redirect(url_for("receipt"))


# ------------------------------------------------------------
# 아직 만들지 않은 페이지: 메뉴 링크가 깨지지 않도록 임시 화면만 보여 줍니다.
# ------------------------------------------------------------
@app.route("/ingredients")
def ingredient_list():
    items = with_d_day(get_ingredients())
    for item in items:
        item["gram_text"] = recipes.gram_text(item["name"], item["quantity"], item["unit"])
    edit = request.args.get("edit") == "1"
    return render_template("ingredient_list.html", items=items, edit=edit)

@app.route("/ingredients/<int:ingredient_id>/update", methods=["POST"])
def ingredient_update(ingredient_id):
    try:
        quantity = float(request.form.get("quantity", ""))
    except ValueError:
        flash("개수는 숫자로 입력해 주세요.")
        return redirect(url_for("ingredient_list", edit=1))

    if quantity < 0:
        flash("개수는 0 이상이어야 해요.")
        return redirect(url_for("ingredient_list", edit=1))

    update_quantity(ingredient_id, quantity)
    return redirect(url_for("ingredient_list", edit=1))


@app.route("/ingredients/<int:ingredient_id>/delete", methods=["POST"])
def ingredient_delete(ingredient_id):
    delete_ingredient(ingredient_id)
    flash("재료를 삭제했어요.")
    return redirect(url_for("ingredient_list", edit=1))

@app.route("/recipes")
def recipe_list():
    return render_template(
        "recipe_list.html",
        recommended=build_recommendations(get_ingredients()),
    )


@app.route("/recipes/<recipe_name>")
def recipe_detail(recipe_name):
    recipe = recipes.get_recipe_view(recipe_name, get_ingredients())
    if recipe is None:
        abort(404)
    return render_template("recipe_detail.html", recipe=recipe)



@app.route("/recipes/<recipe_name>/cook", methods=["POST"])
def recipe_cook(recipe_name):
    recipe = recipes.get_recipe_detail(recipe_name)
    if recipe is None:
        abort(404)

    needs = recipes.make_needs(recipe, get_ingredients())
    result = cooking.complete_cooking(needs)

    if result["shortages"]:
        lack = ", ".join(f"{s['name']} {s['lack']:g}{s['unit']}" for s in result["shortages"])
        flash(f"{recipe_name} 완료! 부족해서 가진 만큼만 차감했어요. (부족: {lack})")
    else:
        flash(f"{recipe_name} 완료! 사용한 재료를 차감했어요.")
    return redirect(url_for("recipe_list"))


if __name__ == "__main__":
    app.run(debug=True)