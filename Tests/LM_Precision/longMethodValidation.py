import os
import csv
import javalang

def method_exists_in_class(source_dir, target_class, target_method):
    for root, _, files in os.walk(source_dir):
        for file in files:
            if not file.endswith(".java"):
                continue
            file_path = os.path.join(root, file)

            try:
                with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()

                tree = javalang.parse.parse(content)

                for _, class_node in tree.filter(javalang.tree.TypeDeclaration):
                    if class_node.name != target_class:
                        continue

                    # Check methods
                    if any(m.name == target_method for m in class_node.methods):
                        return True

                    # Check constructors
                    if any(c.name == target_method for c in class_node.constructors):
                        return True

            except Exception:
                continue
    return False


def scan_from_csv(source_dir, csv_path):
    total, found_total = 0, 0
    output_rows = []

    with open(csv_path, newline='', encoding='utf-8') as csvfile:
        reader = csv.DictReader(csvfile)
        fieldnames = reader.fieldnames + ['Is_Not']
        for row in reader:
            total += 1
            method_name = row['Method'].strip().rstrip(';')
            class_name = row['Class'].strip().rstrip(';')
            if class_name.lower().endswith('.java'):
                class_name = class_name[:-5]

            found = method_exists_in_class(source_dir, class_name, method_name)
            found_total += found

            print(f"{1 if found else 0} - Class: {class_name}, Method: {method_name}")

            row['Is_Not'] = 1 if found else 0
            output_rows.append(row)

    print(f"Total found: {found_total}/{total}")

    # Save updated CSV
    output_csv_path = os.path.splitext(csv_path)[0] + "_with_IsNot.csv"
    with open(output_csv_path, 'w', newline='', encoding='utf-8') as outfile:
        writer = csv.DictWriter(outfile, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(output_rows)


# ---------- Usage ----------
source_dir = r".\jasml_0.10"
csv_path   = r".\jasml 0.10\Long_Methods.csv"

scan_from_csv(source_dir, csv_path)
