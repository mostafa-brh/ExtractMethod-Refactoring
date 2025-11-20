from base_call_graph import *  
from source_code_parser import count_loc
from long_methods_validation import ensure_index, method_exists_in_class
import math
import csv

MIN_STORE_THRESHOLD = 0.50

ignore_files = []


def get_dataset_data(project_path):
    data_path = project_path + '/candidate_Long_Methods.csv'
    res = []

    ensure_index(project_path)

    with open(data_path, newline='', encoding='utf-8') as csvfile:
        spamreader = csv.reader(csvfile, delimiter=' ', quotechar='|')
        for row in spamreader:
            if len(row) > 1:
                method_name = row[0].split(';')[0]
                class_name = row[1].split(';')[0]
                if class_name.lower().endswith('.java'):
                    class_name = class_name[:-5]

                if method_name in ignore_files:
                    continue

                if method_exists_in_class(project_path, class_name, method_name):
                    res.append([method_name, class_name])

    return res


def score_method(DE, num_loc):
    alpha = 2.0
    beta = 0.25
    k = 20

    de_value  = max(0.0, (DE - 1) * alpha)
    loc_value = max(0.0, (math.exp((num_loc - 40) / k) - 1) * beta)
    de_term   = min(de_value, 0.5)
    loc_term  = min(loc_value, 1.0)
    return de_term + loc_term, de_term, loc_term


def de_calculate(method_hir, inter_closeness, exter_closeness, internal_name_to_id, external_name_to_id):
    internal_id = internal_name_to_id.get(method_hir)
    external_id = external_name_to_id.get(method_hir)

    inter_val = inter_closeness.get(internal_id, 0) if internal_id is not None else 0
    exter_val = exter_closeness.get(external_id, 0) if external_id is not None else 0

    DE = (exter_val + 1) / (inter_val + 1)
    return DE, inter_val, exter_val


def get_candidate_functions(graph_res, project_path, min_store_threshold=MIN_STORE_THRESHOLD, progress_cb=None):
    inter_closeness = graph_res['internal_closeness']
    exter_closeness = graph_res['external_closeness']
    internal_name_to_id = graph_res['internal_name_to_id']
    external_name_to_id = graph_res['external_name_to_id']
    unique_methods = graph_res['unique_methods']

    thresholds = [
        (0.50, "0_50"),
        (0.75, "0_75"),
        (1.00, "1"),
        (1.25, "1_25"),
        (1.35, "1_35"),
        (1.45, "1_45"),
    ]

    counter_names = ["0_50", "0_75", "1", "1_25", "1_35", "1_45", "max"]
    counters = {f"total_{n}": 0 for n in counter_names}
    counters.update({f"same_{n}": 0 for n in counter_names})
    found_in_dataset = {tag: set() for tag in counter_names}

    dataset = get_dataset_data(project_path)
    dataset_set = set((m, c) for m, c in dataset)
    base_value = len(dataset)

    candidate_functions = []

    unique_methods_list = list(unique_methods)
    total_methods = len(unique_methods_list)

    # progress init (60..100)
    last_pct = -1
    if progress_cb is not None:
        progress_cb(60)

    for idx, method_hir in enumerate(unique_methods_list, start=1):
        # progress
        if progress_cb is not None and total_methods > 0:
            pct = 60 + int((idx * 40) / total_methods)
            if pct > last_pct:
                progress_cb(pct)
                last_pct = pct

        parts = method_hir.split('->')
        full_class_name = parts[-2]               
        method_signature = parts[-1]              

        result_dict = count_loc(full_class_name, method_signature, project_path)
        if result_dict is None:
            continue

        class_name = full_class_name.split('$', 1)[0]
        is_constructor = method_signature.startswith("<init>")
        simple_method_name = method_signature.split('(')[0]

        method_name_for_dataset = class_name if is_constructor else simple_method_name


        DE, inter_val, exter_val = de_calculate(
            method_hir, inter_closeness, exter_closeness,
            internal_name_to_id, external_name_to_id
        )

        num_loc = result_dict['loc']
        full_method_lines = result_dict['full_method_lines']
        res, de_term, loc_term = score_method(DE, num_loc)

        in_dataset = (method_name_for_dataset, class_name) in dataset_set
        for thr, tag in thresholds:
            if res > thr:
                counters[f"total_{tag}"] += 1
                if in_dataset and (method_name_for_dataset, class_name) not in found_in_dataset[tag]:
                    counters[f"same_{tag}"] += 1
                    found_in_dataset[tag].add((method_name_for_dataset, class_name))

        if res == 1.5:
            counters["total_max"] += 1
            if in_dataset and (method_name_for_dataset, class_name) not in found_in_dataset["max"]:
                counters["same_max"] += 1
                found_in_dataset["max"].add((method_name_for_dataset, class_name))


        if res > min_store_threshold:
            candidate_functions.append({
                "class": class_name,
                "full_class_name": full_class_name,
                "method": simple_method_name if not is_constructor else class_name,
                "method_simple_name": simple_method_name,
                "method_signature": method_signature,
                "num_loc": num_loc,
                "tavan": loc_term,
                "DE": de_term,
                "inter_closeness": inter_val,
                "exter_closeness": exter_val,
                "is_constructor": is_constructor,
                "score": res,
                "full_method_lines": full_method_lines
            })

    # --- print analysis summary to console ---
    def _print_with_percentage(label, key):
        value = counters[key]
        pct = (value / base_value * 100) if base_value != 0 else 0
        print(f"{label}:\n{value} ({pct:.2f} %)")

    print("***********************************************")
    for key, label in [
        ("total_0_50", "0.50"),
        ("total_0_75", "0.75"),
        ("total_1",    "1.00"),
        ("total_1_25", "1.25"),
        ("total_1_35", "1.35"),
        ("total_1_45", "1.45"),
        ("total_max",  "MAX"),
    ]:
        print(f"{label} :")
        print(counters[key])

    for key, label in [
        ("same_0_50", "SAME 0.50"),
        ("same_0_75", "SAME 0.75"),
        ("same_1",    "SAME 1.00"),
        ("same_1_25", "SAME 1.25"),
        ("same_1_35", "SAME 1.35"),
        ("same_1_45", "SAME 1.45"),
        ("same_max",  "SAME MAX"),
    ]:
        _print_with_percentage(label, key)

    # progress finish
    if progress_cb is not None:
        progress_cb(100)

    candidate_functions.sort(key=lambda x: (x["score"], x["num_loc"], x["DE"]))
    return candidate_functions, counters, base_value
