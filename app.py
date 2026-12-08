import json
import math
import os
import re
import uuid
from datetime import date

from flask import (Flask, abort, flash, redirect, render_template, request,
                   send_from_directory, url_for)

from src import recipes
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
app.secret_key = "dev-key"

app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024
UPLOAD_DIR = os.path.join(app.root_path, "uploads")
ALLOWED_EXT = {".jpg", ".jpeg", ".png", ".webp"}
IMAGE_NAME_RE = re.compile(r"^[0-9a-f]{32}\.(jpg|jpeg|png|webp)$")

CONFIDENCE_THRESHOLD = 0.75
UNITS = ("g", "개")
DEFAULT_STORAGE = "냉장"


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


def get_expiring_soon(rows, days=3):
    """소비기한이 확인된 임박 재료를 반환한다."""

    soon = [
        r for r in with_d_day(rows)
        if r["d_day"] is not None
        and 0 <= r["d_day"] <= days
    ]

    return sorted(soon, key=lambda r: r["d_day"])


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


def estimate_expiry_date(name, purchase_date):
    return estimate_storage_check_date(
        name,
        purchase_date,
        DEFAULT_STORAGE
    )


def run_ocr(image_path):
    return process_receipt(image_path)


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


def form_to_item(form_row):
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


def read_form_rows(form):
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


def is_iso_date(text):
    try:
        date.fromisoformat(text)
        return True
    except ValueError:
        return False


def valid_image_name(name):
    if name and IMAGE_NAME_RE.match(name) and os.path.isfile(os.path.join(UPLOAD_DIR, name)):
        return name
    return None


def ocr_result_path(image):
    return os.path.join(UPLOAD_DIR, image + ".json")


def render_review(items, purchase_date, image):
    return render_template("receipt_review.html", items=items,
                           purchase_date=purchase_date or "", image=image,
                           blank_item=BLANK_ITEM)


@app.route("/")
def home():
    return render_template(
        "home.html",
        expiring=get_expiring_soon(get_ingredients()),
    )


@app.route("/receipt")
def receipt():
    return render_template("receipt_upload.html")


@app.route("/receipt/analyze", methods=["POST"])
def receipt_analyze():
    file = request.files.get("receipt")
    if not file or not file.filename:
        flash("영수증 사진을 선택해 주세요.")
        return redirect(url_for("receipt"))

    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in ALLOWED_EXT:
        flash("jpg, png, webp 형식의 사진만 올릴 수 있어요.")
        return redirect(url_for("receipt"))

    os.makedirs(UPLOAD_DIR, exist_ok=True)
    filename = uuid.uuid4().hex + ext
    file.save(os.path.join(UPLOAD_DIR, filename))

    result = run_ocr(os.path.join(UPLOAD_DIR, filename))
    items = [ocr_product_to_item(p) for p in result["products"]]
    if not result["purchase_date"]:
        flash("영수증에서 구매일을 읽지 못했어요. 구매일을 직접 입력해 주세요.")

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

@app.route("/receipt/manual")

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
            continue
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
            "expiry_date": row["expiry_date"],
        })

    if not clean and not errors:
        errors.append("등록할 재료가 없어요. 품목을 하나 이상 입력해 주세요.")

    if errors:
        for message in errors:
            flash(message)
        return render_review([form_to_item(r) for r in rows], purchase_date, image)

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

    return redirect(url_for("home", clear_draft=image or "manual"))


@app.errorhandler(413)
def too_large(_error):
    flash("사진 용량이 너무 커요. 10MB 이하의 사진을 올려 주세요.")
    return redirect(url_for("receipt"))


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
