import csv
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

if __name__ == "__main__":
    rules = load_normalization_rules()

    print("정규화 규칙 개수:", len(rules))

    for rule in rules:
        print(rule)
        