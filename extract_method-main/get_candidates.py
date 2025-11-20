from base_call_graph import *
from source_code_parser import *
from code_graph import *
from long_methods_validation import ensure_index, method_exists_in_class
import math
import csv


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

    print(len(res), res)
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


def get_candidate_functions(graph_res, project_path):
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

    candidate_functions = []

    for method_hir in unique_methods:

        method_parents = method_hir.split('->')
        full_class_name = method_parents[-2]
        method_signature = method_parents[-1]

        result_dict = count_loc(full_class_name, method_signature, project_path)

        class_name = full_class_name.split('$', 1)[0]
        
        is_constructor = method_signature.startswith("<init>")
        
        simple_method_name = method_signature.split('(')[0]
        method_name_for_dataset = class_name if is_constructor else simple_method_name
        
        method_name_for_output = class_name if is_constructor else method_signature

        DE, inter_val, exter_val = de_calculate(method_hir, inter_closeness, exter_closeness, internal_name_to_id, external_name_to_id)


        if result_dict is not None:

            num_loc = result_dict['loc']
            full_method_lines = result_dict['full_method_lines']
            res, de_term, loc_term = score_method(DE, num_loc)

            in_dataset = (method_name_for_dataset, class_name) in dataset_set
            
            # Scores
            for thr, tag in thresholds:
                if res > thr:
                    counters[f"total_{tag}"] += 1
                    if in_dataset and (method_name_for_dataset, class_name) not in found_in_dataset[tag]:
                        counters[f"same_{tag}"] += 1
                        found_in_dataset[tag].add((method_name_for_dataset, class_name))

                    if thr == 1.25 :
                        graph = get_code_graph(full_method_lines, class_name)
                        
                        candidate_functions.append({
                            "class": class_name,
                            "full_class_name": full_class_name,
                            "method": method_name_for_output,
                            "method_simple_name": method_name_for_dataset,
                            "method_signature": method_signature,
                            "num_loc": num_loc,
                            "tavan": loc_term,
                            "DE": de_term,
                            "inter_closeness": inter_val,
                            "exter_closeness": exter_val,
                            "is_constructor": is_constructor,
                            "score": res,
                            "full_method_lines": full_method_lines,
                            "graph" : graph
                        })

            if res == 1.5:
                counters["total_max"] += 1
                if in_dataset and (method_name_for_dataset, class_name) not in found_in_dataset["max"]:
                    counters["same_max"] += 1
                    found_in_dataset["max"].add((method_name_for_dataset, class_name))

    print("0.50 :")
    print(counters["total_0_50"])
    print("0.75 :")
    print(counters["total_0_75"])
    print("1.00 :")
    print(counters["total_1"])
    print("1.25 :")
    print(counters["total_1_25"])
    print("1.35 :")
    print(counters["total_1_35"])
    print("1.45 :")
    print(counters["total_1_45"])
    print("MAX :")
    print(counters["total_max"])
    print("***********************************************")

    base_value = len(dataset)

    def print_with_percentage(label, key):
        value = counters[key]
        percentage = (value / base_value * 100) if base_value != 0 else 0
        print(f"{label}:\n{value} ({percentage:.2f} %)")

    print_with_percentage("SAME 0.50", "same_0_50")
    print_with_percentage("SAME 0.75", "same_0_75")
    print_with_percentage("SAME 1.00", "same_1")
    print_with_percentage("SAME 1.25", "same_1_25")
    print_with_percentage("SAME 1.35", "same_1_35")
    print_with_percentage("SAME 1.45", "same_1_45")
    print_with_percentage("SAME MAX", "same_max")

    # ----- Report missed (dataset items not captured) -----
    def report_missed(tag, write_csv=False):
        missed = dataset_set - found_in_dataset[tag]
        print(f"\nMISSED in SAME {tag} (false negatives): {len(missed)}")
        for m_name, c_name in list(missed)[:50]:
            print(f"- {c_name}.{m_name}")

        if write_csv:
            out_path = f"missed_{tag}.csv"
            with open(out_path, "w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["class_name", "method_name"])
                for m_name, c_name in missed:
                    w.writerow([c_name, m_name])
            print(f"[saved] {out_path}")

    for tag in ["0_50", "0_75", "1", "1_25", "1_35", "1_45"]:
        report_missed(tag, write_csv=False)


    candidate_functions.sort(key=lambda x: (x["score"], x["num_loc"], x["DE"]))


    return candidate_functions


