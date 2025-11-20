import sys
import re
import os
import datetime
import json
from alive_progress import alive_bar
import matplotlib.pyplot as plt
from get_candidates import get_candidate_functions
from base_call_graph import calculate_closeness


# Java source code directory
project_path = sys.argv[1]

# JAR directory
project_jar = sys.argv[2]

# Project name
project_name = os.path.basename(project_path.rstrip("/"))

# Output Directory
output_dir = os.path.join("output", project_name, "long_methods")
os.makedirs(output_dir, exist_ok=True)

print("💬 Generating Call File...")
def generate_call_file(project_path, project_jar):
    os.system(f"java -jar javacg-0.1-SNAPSHOT-static.jar {project_jar} > {project_path}/call.txt")

# File path to static call graph
generate_call_file(project_path, project_jar)
call_file_path = os.path.join(project_path, "call.txt")

print("🚀 Starting long method detection...")

# Step 1: Build internal and external call graphs from call.txt
print("🧮 Calculating closeness centrality...")
graph_res = calculate_closeness(call_file_path)

# Step 2: Identify long method candidates
print("🔍 Extracting long method candidates...")
candidates = get_candidate_functions(graph_res, project_path)


# Step 4: Write results to file
output_file = os.path.join(output_dir, f"long_methods_{project_name}.txt")

print(f"\n🗃️ Saving long methods data ...")

with open(output_file, "w", encoding="utf-8") as f:
    f.write(f"✅ Total long methods detected: {len(candidates)}\n\n")
    for idx, func in enumerate(candidates, start=1):
        f.write(f"{idx}.\n")
        f.write(f"Method : {func['method']}\n")
        f.write(f"Class : {func['class']}\n")
        f.write(f"Score : {func['score']:.4f}\n")
        f.write("\n")
print(f"\n✅ Total long methods detected: {len(candidates)}")
print(f"📁 Output saved to: {output_file}")