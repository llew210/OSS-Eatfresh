from src.receipt_ocr import analyze_receipt

from src.normalizer import(
    load_normalization_rules,
    normalize_product,
    normalize_candidates,
    recommend_product_candidates
)

def process_receipt(image_path):

    receipt_data = analyze_receipt(image_path)

    rules = load_normalization_rules()

    normalize_products = []

    for product in receipt_data["products"]:

        normalized_product = normalize_product(
            product,
            rules
        )

        normalized_product["normalized_candidates"] = normalize_candidates(
            product,
            rules
        )

        normalized_product["similar_name_candidates"] = recommend_product_candidates(
            product,
            rules
        )   

        normalized_product["product_no"] = product.get(
            "product_no"
        )

        normalized_product["quantity_source"] = product.get(
            "quantity_source"
        )

        normalize_products.append(normalized_product)

    result = {
        "purchase_date": receipt_data["purchase_date"],
        "products": normalize_products
    }

    return result