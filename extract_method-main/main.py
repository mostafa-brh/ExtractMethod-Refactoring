import sys
import re
import os
import datetime
import json
import numpy as np
from alive_progress import alive_bar
import matplotlib.pyplot as plt
from get_candidates import get_candidate_functions
from base_call_graph import calculate_closeness
from code_graph import plot_method_graph
from extract_refactoring_candidates import *
from specify_destination_class import define_destination_class

def generate_call_file(project_path, project_jar):
    os.system(f"java -jar javacg-0.1-SNAPSHOT-static.jar {project_jar} > {project_path}/call.txt")

def save_unique_classes(graph_res, output_dir, project_name):
    path = os.path.join(output_dir, f"{project_name}_unique_classes.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"Unique class count: {graph_res['unique_class_count']}\n")
        f.write("Unique classes:\n")
        for cls in sorted(graph_res['unique_classes']):
            f.write(cls + "\n")
    return path

def save_unique_methods(graph_res, output_dir, project_name):
    path = os.path.join(output_dir, f"{project_name}_unique_methods.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"Unique Methods count: {graph_res['unique_method_count']}\n")
        f.write("Unique Methods:\n")
        for cls in sorted(graph_res['unique_methods']):
            f.write(cls + "\n")
    return path

def save_long_methods(output_file, candidates):
    with open(output_file, "w", encoding="utf-8") as f:
        f.write(f"✅ Total long methods detected: {len(candidates)}\n\n")
        for idx, func in enumerate(candidates, start=1):
            f.write(f"{idx}.\n")
            f.write(f"Method : {func['method']}\n")
            f.write(f"Class : {func['class']}\n")
            f.write(f"LOC : {func['num_loc']}\n")
            f.write(f"Tavan : {func['tavan']}\n")
            f.write(f"DE : {func['DE']:.4f}\n")
            f.write(f"Exter Closeness : {func['exter_closeness']:.4f}\n")
            f.write(f"Inter Closeness : {func['inter_closeness']:.4f}\n")
            f.write(f"Constructor : {'Yes' if func.get('is_constructor') else 'No'}\n")
            f.write(f"Score : {func['score']:.4f}\n")
            f.write("\n")

def plot_all_method_graphs(candidates, project_name): 
    for func in candidates:
        G = func["graph"]
        method_name = func["method"]
        class_name = func["class"]
        if G is None:
            continue
        graph_method_name = re.split(r'\(', method_name)[0]
        graph_filename = f'output/{project_name}/graphs/{class_name}_{graph_method_name}.png'
        # print(f"Plotting dependency graph to {graph_filename}")
        plot_method_graph(G, graph_filename)

def save_long_methods_java_code(java_output_file, candidates):
    with open(java_output_file, "w", encoding="utf-8") as f_java:
        for idx, func in enumerate(candidates, start=1):
            f_java.write(f"//{idx}\n")
            method_code = "".join(func['full_method_lines'])
            f_java.write(method_code)
            f_java.write("\n\n")

def get_node_contents(node_numbers, graph):
    result = []
    for index in node_numbers:
        line = graph.nodes[index]['content']
        result.append(line)
    return result

def append_refactor_candidate(output_refactor_file,
                              counter,
                              best,
                              extracted_lines,
                              method_name,
                              class_name,
                              best_class,
                              input_dependency,
                              return_dependency,
                              graph,
                              get_node_contents):
    
    with open(output_refactor_file, "a", encoding="utf-8") as fout:
        fout.write(f"\n================ {counter}. Refactoring Candidate ================\n")
        fout.write(f"🏆 Best candidate → score={best['rank_score']:.2f}, Node Numbers={extracted_lines}\n")
        fout.write(f"Method Name: {method_name}\n")
        fout.write(f"Class Name: {class_name}\n")
        fout.write(f"Destination Class: {best_class}\n")
        fout.write(f"Extracted Nodes: {extracted_lines}\n")
        fout.write("Node Contents:\n")
        lines = get_node_contents(extracted_lines, graph)
        for index in lines:
            fout.write(f"{index}\n")

        fout.write(f"\nInput Dependency: {input_dependency}\n")
        lines = get_node_contents(input_dependency, graph)
        for index in lines:
            fout.write(f"{index}\n")

        fout.write(f"\nReturn Dependency: {return_dependency}\n")
        lines = get_node_contents(return_dependency, graph)
        for index in lines:
            fout.write(f"{index}\n")
        fout.write("-------------------------------------------------------------\n\n")

def save_refactor_json(function,
                       counter,
                       class_name,
                       method_name,
                       best_class,
                       graph,
                       extracted_lines,
                       input_dependency,
                       return_dependency,
                       output_dir):

    method_refactored_data = {
        "method_name": method_name,
        "class_name": class_name,
        "destination_class": best_class
    }
    json_data = method_refactored_data
    refactoring_result = get_refactoring_json_data(
        graph,
        extracted_lines,
        input_dependency,
        return_dependency
    )
    json_data.update(refactoring_result)
    json_data_simple = json_data.copy()
    json_data["original_method_code"] = "".join(function['full_method_lines'])
    
    # Save JSON
    json_filename = f"{counter}_{class_name}_{method_name}.json"
    json_output_path = os.path.join(output_dir, json_filename)
    
    try:
        with open(json_output_path, "w", encoding="utf-8") as json_f:
            json.dump(json_data, json_f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"Error saving JSON: {e}")

    return json_data_simple

def save_aggregate_json(project_name, aggregate_candidates, output_dir):
    aggregate_path = os.path.join(output_dir, f"refactor_candidates_{project_name}.json")

    try:
        with open(aggregate_path, "w", encoding="utf-8") as f:
            json.dump(aggregate_candidates, f, indent=2, ensure_ascii=False)
        print(f"\n📦 Aggregate JSON saved to: {aggregate_path}")
    except Exception as e:
        print(f"Error saving aggregate JSON: {e}")

def plot_data(classes_data, project_dir_name, out_dir):
    labels = []
    before_ratio_values = []
    after_ratio_values = [] 

    counter = 0
    pos_counter = 0      
    negative_counter = 0 
    neutral_counter = 0

    for data in classes_data:
        
        ratios = data.get('method_ratios', {})
        
        ratio_before = ratios.get('cohesion_coupling_before', 0.0)
        ratio_after = ratios.get('cohesion_coupling_after', 0.0)

        if ratio_after > ratio_before:
            pos_counter += 1
        elif ratio_after < ratio_before:
            negative_counter += 1
        else:
            neutral_counter += 1

        labels.append(f'C{counter}')
        before_ratio_values.append(ratio_before)
        after_ratio_values.append(ratio_after)
        counter += 1

    print(f"Refactorings with improved C/C ratio: {pos_counter}")
    print(f"Refactorings with worsened C/C ratio: {negative_counter}")
    print(f"Refactorings with no C/C ratio change: {neutral_counter}")
    print(f"Total processed: {counter}")

    # compute cohesion/coupling avg + delta
    avg_cc_before = float(np.mean(before_ratio_values)) if before_ratio_values else 0.0
    avg_cc_after  = float(np.mean(after_ratio_values)) if after_ratio_values else 0.0
    delta_cc      = avg_cc_after - avg_cc_before
    pct_cc        = (delta_cc / avg_cc_before * 100.0) if avg_cc_before else 0.0
    print(f"[Cohesion] Avg Before: {avg_cc_before:.2f} | Avg After: {avg_cc_after:.2f} | Δ: {delta_cc:.2f} | %Δ: {pct_cc:.2f}%")
    
    # save cohesion / coupling metrics as txt in the same out_dir
    os.makedirs(out_dir, exist_ok=True)
    cc_txt_path = os.path.join(out_dir, f"{project_dir_name}_cohesion_metrics.txt")
    with open(cc_txt_path, "w", encoding="utf-8") as f:
        f.write(f"Avg C/C Before      : {avg_cc_before:.4f}\n")
        f.write(f"Avg C/C After       : {avg_cc_after:.4f}\n")
        f.write(f"Delta               : {delta_cc:.4f}\n")
        f.write(f"Percent Change      : {pct_cc:.2f}%\n")
        f.write(f"Improved C/C ratio  : {pos_counter}\n")
        f.write(f"Worsened C/C ratio  : {negative_counter}\n")
        f.write(f"No C/C ratio change : {neutral_counter}\n")
        f.write(f"Total               : {counter}\n")

    if not labels:
        print("No data to plot.")
        return None

    x = np.arange(len(labels))
    width = 0.35

    fig, ax = plt.subplots()
    
    ax.bar(x - width/2, before_ratio_values, width, label='Before Refactoring')
    ax.bar(x + width/2, after_ratio_values, width, label='After Refactoring')

    ax.set_ylabel('Cohesion / Coupling Ratio')
    ax.set_title(f"{project_dir_name}")
    ax.legend()
     
    fig.tight_layout()
    
    out_path = os.path.join(out_dir, f"{project_dir_name}_ratio_impact.png") 
    fig.savefig(out_path, dpi=300)
    plt.close(fig)
    return out_path

def plot_statement_numbers(statement_numbers, project_dir_name, out_dir):
    old_statement = []
    new_statement = []

    for number in statement_numbers:
        # number = (old_statement, reduced_statement)  → new = old - reduced
        old_statement.append(number[0])
        new_statement.append(number[0] - number[1])

    # compute Statements avg + delta
    avg_old_statement = float(np.mean(old_statement)) if old_statement else 0.0
    avg_new_statement = float(np.mean(new_statement)) if new_statement else 0.0
    delta_statement   = avg_new_statement - avg_old_statement
    pct_statement     = (delta_statement / avg_old_statement * 100.0) if avg_old_statement else 0.0
    print(f"[Statements] Avg Before: {avg_old_statement:.2f} | Avg After: {avg_new_statement:.2f} | Δ: {delta_statement:.2f} | %Δ: {pct_statement:.2f}%")
    
    # save statements metrics as txt in the same out_dir
    os.makedirs(out_dir, exist_ok=True)
    stm_txt_path = os.path.join(out_dir, f"{project_dir_name}_statements_metrics.txt")
    with open(stm_txt_path, "w", encoding="utf-8") as f:
        f.write(f"Avg Statements Before : {avg_old_statement:.2f}\n")
        f.write(f"Avg Statements After  : {avg_new_statement:.2f}\n")
        f.write(f"Delta (Avg)           : {delta_statement:.2f}\n")
        f.write(f"Percent Change        : {pct_statement:.2f}%\n")
    
    x = np.arange(len(old_statement))

    fig, ax = plt.subplots()
    ax.plot(x, old_statement, 'o-', label='Before refactoring')
    ax.plot(x, new_statement, 'o-', label='After refactoring')

    ax.set_title(project_dir_name)
    ax.set_ylabel('Number of Statements')
    ax.legend()

    fig.tight_layout()
    out_path = os.path.join(out_dir, f"{project_dir_name}_statements.png")
    fig.savefig(out_path, dpi=300)
    plt.close(fig)
    return out_path

def main():
    start = datetime.datetime.now()

    # Java source code directory
    project_path = sys.argv[1]
    
    # JAR directory
    project_jar = sys.argv[2]

    # Project name
    project_name = os.path.basename(project_path.rstrip("/"))

    # long_methods Output Directory
    output_dir = os.path.join("output", project_name, "long_methods")
    os.makedirs(output_dir, exist_ok=True)

    print("💬 Generating Call File...")

    # File path to static call graph
    generate_call_file(project_path, project_jar)
    call_file_path = os.path.join(project_path, "call.txt")

    print("🚀 Starting long method detection...")

    # Step 1: Build internal and external call graphs from call.txt
    print("🧮 Calculating closeness centrality...")
    graph_res = calculate_closeness(call_file_path)

    # Save unique classes
    classes_file = save_unique_classes(graph_res, output_dir, project_name)

    # Save unique methods
    methods_file = save_unique_methods(graph_res, output_dir, project_name)

    print("📁 Output saved to unique_output.txt")

    # Step 2: Identify long method candidates
    print("🔍 Extracting long method candidates...")
    candidates = get_candidate_functions(graph_res, project_path)

    # Step 3: Visualizing method graphs
    os.makedirs(f'output/{project_name}/graphs', exist_ok=True)
    print("\n📉 Rendering graphs for methods...")
    plot_all_method_graphs(candidates, project_name)

    # Step 4: Write results to file
    output_file = os.path.join(output_dir, f"long_methods_{project_name}.txt")

    print(f"\n🗃️ Saving long methods data ...")
    # Save Long Methods Data
    save_long_methods(output_file, candidates)
    print(f"\n✅ Total long methods detected: {len(candidates)}")
    print(f"📁 Output saved to: {output_file}")

    java_output_file = os.path.join(output_dir, f"long_methods_code_{project_name}.java")
    print(f"\n✍️  Writing long methods code to: {java_output_file}")
    save_long_methods_java_code(java_output_file, candidates)

    # Step 5: Extracting Refactoring Candidates
    print(f"\n🎯 Extracting refactoring candidates ...")
    refactorCandidates = get_candidate_refactorings(candidates)

    # Step 6: Generating Ranked Extract Candidates
    print(f"\n🚩 START ...")

    output_dir = os.path.join("output", project_name, "extract_refactoring_candidates")
    os.makedirs(output_dir, exist_ok=True)

    output_refactor_file = os.path.join(output_dir, f"refactor_candidates_{project_name}.txt")

    statement_numbers = []
    new_classes_info = []
    all_refactor_candidate = []
    with alive_bar(len(refactorCandidates)) as bar:
        counter = 1
        for function in refactorCandidates:
            bar()
            method_name = function["method_simple_name"]
            method_signature = function["method_signature"]
            class_name = function["class"]
            full_class_name = function["full_class_name"]
            graph = function["graph"]
            total_nodes = graph.number_of_nodes()
            
            renked_res = get_ranked_extracts(function)
            if renked_res:
                print('method %s of class %s has been refactored' % (method_name, class_name))
                # Step 7: Select Best Extract SubGraph 
                best = renked_res[0]
                extracted_lines = best['extracted_lines']
                input_dependency = best['input_dependency']
                return_dependency = best['return_dependency']

                # Step 8: Select Best Destination Class 
                best_payload, best_class = define_destination_class(graph_res, method_signature, full_class_name)

                if best_class is not None and best_payload is not None:
                    print('new class is %s '%(best_class))
                    new_classes_info.append(best_payload)

                statement_numbers.append((total_nodes, len(extracted_lines)))

                print(f"best candidate → node numbers={extracted_lines}")
                print("----------------------------------------")
                
                # Final JSON data (Extracted Methods)
                json_data_simple = save_refactor_json(
                    function=function,
                    counter=counter,
                    class_name=class_name,
                    method_name=method_name,
                    best_class=best_class,
                    graph=graph,
                    extracted_lines=extracted_lines,
                    input_dependency=input_dependency,
                    return_dependency=return_dependency,
                    output_dir=output_dir
                )
                all_refactor_candidate.append(json_data_simple)

                # Final Data (Extracted Methods)
                append_refactor_candidate(
                    output_refactor_file=output_refactor_file,
                    counter=counter,
                    best=best,
                    extracted_lines=extracted_lines,
                    method_name=method_name,
                    class_name=class_name,
                    best_class=best_class,
                    input_dependency=input_dependency,
                    return_dependency=return_dependency,
                    graph=graph,
                    get_node_contents=get_node_contents
                )

                counter += 1
    
    # Save All Refactor Candidate
    save_aggregate_json(project_name, all_refactor_candidate, output_dir)
    last = datetime.datetime.now()
    # Step 9: Generating Cohesion & LOC Chart
    print(f"\n📊 Generating Cohesion & LOC Chart ...")
    results_dir = os.path.join("output", project_name, "results")
    os.makedirs(results_dir, exist_ok=True)

    cohesion_chart_path = plot_data(new_classes_info, project_name, results_dir)
    statement_chart_path = plot_statement_numbers(statement_numbers, project_name, results_dir)

    # Step 10: Finesh
    print(f"\n🏁 Finish")

main()