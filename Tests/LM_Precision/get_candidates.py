from base_call_graph import *
from source_code_parser import *
import math
import csv


ignore_files = []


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

            
            # Scores
            for thr, tag in thresholds:
                if res > thr:
                    counters[f"total_{tag}"] += 1

                    if thr == 1.25 :
                        
                        candidate_functions.append({
                            "class": class_name,
                            "method": method_name_for_dataset,
                            "score": res,
                        })

            if res == 1.5:
                counters["total_max"] += 1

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


    candidate_functions.sort(key=lambda x: (x["score"]))


    return candidate_functions


