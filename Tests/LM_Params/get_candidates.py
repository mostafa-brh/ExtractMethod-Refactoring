from base_call_graph import *
from source_code_parser import count_loc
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
    # print(len(res), res)
    return res

def score_method(DE, num_loc, alpha=2.0, beta=0.25, k=20):
    """Parametric scoring function used across the grid search."""
    de_value  = max(0.0, (DE - 1) * alpha)
    loc_value = max(0.0, (math.exp((num_loc - 40) / k) - 1) * beta)
    de_term   = min(de_value, 0.5)
    loc_term  = min(loc_value, 1.0)
    return de_term + loc_term

def de_calculate(method_hir, inter_closeness, exter_closeness, internal_name_to_id, external_name_to_id):
    internal_id = internal_name_to_id.get(method_hir)
    external_id = external_name_to_id.get(method_hir)
    inter_val = inter_closeness.get(internal_id, 0) if internal_id is not None else 0
    exter_val = exter_closeness.get(external_id, 0) if external_id is not None else 0
    DE = (exter_val + 1) / (inter_val + 1)
    return DE

# one-time cache builder
def prepare_project_cache(graph_res, project_path):

    inter_closeness = graph_res['internal_closeness']
    exter_closeness = graph_res['external_closeness']
    internal_name_to_id = graph_res['internal_name_to_id']
    external_name_to_id = graph_res['external_name_to_id']
    unique_methods = graph_res['unique_methods']

    dataset = get_dataset_data(project_path)
    dataset_set = set((m, c) for m, c in dataset)
    base_value = len(dataset)

    records = []
    for method_hir in unique_methods:

        method_parents = method_hir.split('->')
        full_class_name = method_parents[-2]
        method_signature = method_parents[-1]

        class_name = full_class_name.split('$', 1)[0]
        
        is_constructor = method_signature.startswith("<init>")

        simple_method_name = method_signature.split('(')[0]
        method_name_for_dataset = class_name if is_constructor else simple_method_name

        result = count_loc(full_class_name, method_signature, project_path)
        if result is None:
            continue
        num_loc = result['loc']

        DE = de_calculate(method_hir, inter_closeness, exter_closeness, internal_name_to_id, external_name_to_id)

        records.append({
            "class_name": class_name,
            "method_name": method_name_for_dataset,
            "DE": DE,
            "loc": num_loc,
            "in_gt": (method_name_for_dataset, class_name) in dataset_set
        })

    return {
        "records": records,
        "dataset_set": dataset_set,
        "base_value": base_value
    }

# fast recall on top of the cache
def recall_for_params(cache, alpha=2.0, beta=0.25, k=20, threshold=1.25):
    """
    Compute recall (%) for given alpha/beta/k using the precomputed cache.
    Only lightweight math happens here.
    """
    base = cache["base_value"]
    if base == 0:
        return 0.0

    same = 0
    total = 0
    counted_same = set()
    for r in cache["records"]:
        s = score_method(r["DE"], r["loc"], alpha=alpha, beta=beta, k=k)
        if s > threshold:
            total += 1
            key = (r["method_name"], r["class_name"])
            if r["in_gt"] and key not in counted_same:
                same += 1
                counted_same.add(key)

    return (same / base) * 100.0


# Backward-compatible function
def get_candidate_functions(graph_res, project_path, alpha=2.0, beta=0.25, k=20, threshold=1.25):

    cache = prepare_project_cache(graph_res, project_path)
    return recall_for_params(cache, alpha=alpha, beta=beta, k=k, threshold=threshold)
