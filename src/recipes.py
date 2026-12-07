import json
import os

base_dir = os.path.dirname(os.path.abspath(__file__))
json_path = os.path.join(base_dir, "..", "data", "reference", "recipes_demo.json")

with open(json_path, "r", encoding="utf-8") as f:
    recipes = json.load(f)

unit_path = os.path.join(base_dir, "..", "data", "reference", "unit_conversion.json")

with open(unit_path, "r", encoding="utf-8") as f:
    gram_per_piece = json.load(f)

basic_items = ["소금","간장","설탕","후추","참기름"]

def get_names(recipe):
    names = []
    for item in recipe["ingredients"]:
        names.append(item["name"])
    return names


def count_urgent(recipe,urgent_item):
    count = 0
    for name in get_names(recipe):
        if name in urgent_item:
            count += 1
    return count

def have_rate(recipe, my_items):
    count = 0
    total = 0
    for name in get_names(recipe):
        if name not in basic_items:
            total += 1
            if name in my_items:
                count += 1
    if total == 0:
        return 1.0
    return count / total

def min_d_day(recipe, urgent_days):
    days = []
    for name in get_names(recipe):
        if name in urgent_days:
            days.append(urgent_days[name])
    if days:
        return min(days)
    return 99

def recommend(urgent_days, my_items):
    if not my_items:      
        return []
    result = sorted(
        recipes,
        key=lambda r: (min_d_day(r, urgent_days),
                       -count_urgent(r, urgent_days),
                       -have_rate(r, my_items))
    )
    return result[:3]

def make_storage_text(recipe):
    storage = recipe["storage"]
    if storage["fridge"]:
        fridge = "냉장 가능(" + str(storage["fridge_days"]) + "일)"
    else:
        fridge = "냉장 불가"
    if storage["freezer"]:
        freezer = "냉동 가능"
    else:
        freezer = "냉동 비추천"
    return fridge + ", " + freezer

def make_result_text(urgent_items, my_items):
    texts = []
    rank = 1
    for r in recommend(urgent_items, my_items):
        rate = round(have_rate(r, my_items) * 100)
        texts.append(str(rank) + "순위:" + r["name"] + " (보유율 " + str(rate) + "%) / " + make_storage_text(r))
        rank += 1
    return texts

def get_recipe_detail(name):
    for r in recipes:
        if r["name"] == name:
            return r
    return None

def make_ingredient_text(name):
    recipe = get_recipe_detail(name)
    if recipe is None:
        return ["레시피를 찾을 수 없습니다."]
    texts = []
    for item in recipe["ingredients"]:
        texts.append(item["name"] + " " + str(item["amount"]) + item["unit"])
    return texts

def make_detail_text(name):
    recipe = get_recipe_detail(name)
    if recipe is None:
        return ["레시피를 찾을 수 없습니다."]
    texts = []
    number = 1
    for step in recipe["steps"]:
        texts.append(str(number) + ". " + step)
        number += 1
    return texts

def get_missing(recipe, my_items):
    missing = []
    for name in get_names(recipe):
        if name not in basic_items and name not in my_items:
            missing.append(name)
    return missing

def make_recipe_dict(recipe, my_items):
    return{
        "name":recipe["name"],
        "servings": recipe["servings"],
        "match_rate": have_rate(recipe, my_items),
        "missing": get_missing(recipe, my_items),
        "ingredients": recipe["ingredients"],
        "steps": recipe["steps"],
        "storage_text": make_storage_text(recipe),
    }

def recommend_dicts(urgent_items, my_items):
    result = []
    for r in recommend(urgent_items, my_items):
        result.append(make_recipe_dict(r, my_items))
    return result

def get_recipe_dict(name, my_items):
    recipe = get_recipe_detail(name)
    if recipe is None:
        return None
    return make_recipe_dict(recipe, my_items) 

def convert_amount(name, amount, from_unit, to_unit):
    if from_unit == to_unit:
        return amount
    if name not in gram_per_piece:
        return None
    if from_unit == "개" and to_unit == "g":
        return amount * gram_per_piece[name]
    if from_unit == "g" and to_unit == "개":
        return amount / gram_per_piece[name]
    return None

def get_shortage(recipe, stock_rows):
    short = []

    for item in recipe["ingredients"]:
        name = item["name"]
        need = item["amount"]
        unit = item["unit"]

        have = 0
        for row in stock_rows:
            if row["name"] == name:
                converted = convert_amount(name, row["quantity"], row["unit"], unit)
                if converted is not None:
                    have += converted

        if have < need:
            short.append({"name": name, "lack": need - have, "unit": unit})

    return short

def format_number(n):
    n = round(n, 1)
    if n == int(n):
        return str(int(n))
    return str(n)

def gram_text(name, quantity, unit):
    if unit == "개" and name in gram_per_piece:
        return "약 " + format_number(quantity * gram_per_piece[name]) + "g"
    return ""

def get_recipe_view(name, stock_rows):
    recipe = get_recipe_detail(name)
    if recipe is None:
        return None

    ingredients = []
    missing = []
    for item in recipe["ingredients"]:
        have = 0
        for row in stock_rows:
            if row["name"] == item["name"]:
                converted = convert_amount(item["name"], row["quantity"], row["unit"], item["unit"])
                if converted is not None:
                    have += converted

        if have >= item["amount"]:
            status = "ok"
        elif have > 0:
            status = "short"
        else:
            status = "none"

        if status == "none":
            have_text = "보유: 없음"
        else:
            have_text = "보유: " + format_number(have) + item["unit"]

        if status != "ok":
            missing.append(item["name"])

        ingredients.append({
            "name": item["name"],
            "amount": item["amount"],
            "unit": item["unit"],
            "status": status,
            "have_text": have_text,
        })

    return {
        "name": recipe["name"],
        "servings": recipe["servings"],
        "time": recipe.get("time"),
        "difficulty": recipe.get("difficulty"),
        "storage_text": make_storage_text(recipe),
        "ingredients": ingredients,
        "steps": recipe["steps"],
        "missing": missing,
        "can_cook": len(missing) == 0,
    }

def make_needs(recipe, stock_rows):
    needs = []
    for item in recipe["ingredients"]:
        name = item["name"]
        amount = item["amount"]
        unit = item["unit"]

        for row in stock_rows:
            if row["name"] == name:
                converted = convert_amount(name, amount, unit, row["unit"])
                if converted is not None:
                    amount = round(converted, 2)
                    unit = row["unit"]
                break

        needs.append({"name": name, "amount": amount, "unit": unit})
    return needs

#테스트용
if __name__ == "__main__":
    urgent_days = {"두부": 1, "양파": 2, "파": 2}
    my_items = ["두부","양파","계란"]
    for text in make_result_text(urgent_days, my_items):
        print(text)

    print("----- 재료 -----")
    for text in make_ingredient_text("된장찌개"):
        print(text)

    print("----- 만드는 법 -----")
    for text in make_detail_text("된장찌개"):
        print(text)

    print("----- 딕셔너리 추천 -----")
    for d in recommend_dicts(urgent_items, my_items):
        print(d["name"], d["match_rate"], d["missing"])

    print("----- 딕셔너리 상세 -----")
    print(get_recipe_dict("된장찌개", my_items))

    print("----- 부족 재료 -----")
    stock = [
        {"name": "애호박", "quantity": 1, "unit": "개"},
        {"name": "계란", "quantity": 15, "unit": "개"},
    ]
    print(get_shortage(get_recipe_detail("애호박 계란말이"), stock))

    print("----- 상세 화면용 -----")
    view = get_recipe_view("애호박 계란말이", stock)
    for i in view["ingredients"]:
        print(i["name"], i["status"], i["have_text"])