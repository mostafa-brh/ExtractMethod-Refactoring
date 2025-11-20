from get_candidates import prepare_project_cache, recall_for_params, score_method
from base_call_graph import calculate_closeness
import os
import csv

# Projects with paths and JAR files
projects = [
    {"path": "argouml-VERSION_0_34",          "jar": "argouml-VERSION_0_34/argouml.jar"},
    {"path": "freemind-src-0.9.0",            "jar": "freemind-src-0.9.0/freemind.jar"},
    {"path": "jfreechart-1.0.14",             "jar": "jfreechart-1.0.14/jfreechart-1.0.14.jar"},
    {"path": "jEdit",                         "jar": "jEdit/jedit.jar"},
    {"path": "apache-ant-1.8.3",              "jar": "apache-ant-1.8.3/ant-1.8.3.jar"},
    {"path": "cassandra-cassandra-1.1.0",     "jar": "cassandra-cassandra-1.1.0/cassandra-all-1.1.0.jar"},
    {"path": "derby-10.9.1.0",                "jar": "derby-10.9.1.0/derby-10.9.1.0.jar"},
    {"path": "hsqldb-2.2.8",                  "jar": "hsqldb-2.2.8/hsqldb-2.2.8.jar"},
    {"path": "jhotdraw7",                     "jar": "jhotdraw7/jhotdraw-7.6.0.jar"},
]

# Search space
ALPHAS = [1.0, 1.5, 2.0, 2.5, 3.0]
BETAS  = [0.10, 0.15, 0.20, 0.25, 0.30]
KS     = [10, 15, 20, 25, 30]

THRESHOLD = 1.25    # fixed decision threshold
EPS       = 0.50     # near-optimal tolerance (pp) for avg_recall

def generate_call_file(project_path, project_jar):
    """Generate the call graph file (call.txt) using javacg (once per project)."""
    os.system(
        f"java -jar javacg-0.1-SNAPSHOT-static.jar {project_jar} > {os.path.join(project_path, 'call.txt')}"
    )

def metrics_on_cache(cache, a, b, k, threshold=THRESHOLD):
    """
    Compute metrics on a prebuilt cache (no I/O):
      - recall_th : threshold-based recall (%) at 'threshold'
      - selected  : number of selected items (score > threshold)
      - sel_rate  : selection rate (%) = selected / total * 100
    """
    recall_th = recall_for_params(cache, alpha=a, beta=b, k=k, threshold=threshold)

    records = cache["records"]
    total   = len(records)

    selected = 0
    for r in records:
        s = score_method(r["DE"], r["loc"], alpha=a, beta=b, k=k)
        if s > threshold:
            selected += 1
    sel_rate = (selected / total) * 100.0 if total else 0.0

    return recall_th, selected, sel_rate

print("🚀 Starting long method detection (Grid Search with recall + size control)...")

# Step 1) Pre-compute closeness and caches once per project
proj_caches = {}
for proj in projects:
    project_path = proj["path"]
    project_name = os.path.basename(project_path.rstrip("/"))
    project_jar  = proj["jar"]

    print(f"\n💬 Processing project: {project_name}")
    print("   📂 Generating Call File (once)...")
    generate_call_file(project_path, project_jar)

    call_file_path = os.path.join(project_path, "call.txt")
    print("   📊 Calculating closeness centrality...")
    graph_res = calculate_closeness(call_file_path)

    print("   🧊 Building project cache (LOC & DE computed once)...")
    cache = prepare_project_cache(graph_res, project_path)
    proj_caches[project_name] = cache

# Step 2) Grid Search (collect metrics for every (a,b,k))
results = []  # [ ((a,b,k), per_project_dict, agg_dict), ... ]

for a in ALPHAS:
    for b in BETAS:
        for k in KS:
            per_recalls   = []
            per_selected  = []
            per_sel_rates = []

            for pname, cache in proj_caches.items():
                r_th, sel, sel_rate = metrics_on_cache(cache, a, b, k, threshold=THRESHOLD)
                per_recalls.append(r_th)
                per_selected.append(sel)
                per_sel_rates.append(sel_rate)

            nproj = len(proj_caches) if proj_caches else 1
            avg_recall    = sum(per_recalls)   / nproj
            avg_selected  = sum(per_selected)  / nproj
            avg_sel_rate  = sum(per_sel_rates) / nproj

            agg = {
                "avg_recall":   avg_recall,
                "avg_selected": avg_selected,
                "avg_sel_rate": avg_sel_rate,
            }
            per = {
                "recall":   per_recalls,
                "selected": per_selected,
                "sel_rate": per_sel_rates,
            }
            results.append(((a, b, k), per, agg))

# Step 3) Print ALL combinations (sorted), then select BEST (near-optimal rule)
def sort_key(item):
    """Sort by higher avg_recall, then lower avg_sel_rate."""
    (a, b, k), _, agg = item
    return (-agg["avg_recall"], agg["avg_sel_rate"], a, b, k)

results_sorted = sorted(results, key=sort_key)

# Determine the near-optimal set by epsilon on avg_recall
max_recall = max(x[2]["avg_recall"] for x in results_sorted) if results_sorted else 0.0
near = [x for x in results_sorted if (max_recall - x[2]["avg_recall"]) <= EPS]
near_sorted = sorted(near, key=lambda x: (x[2]["avg_sel_rate"], x[0][0], x[0][1], x[0][2]))

best_combo = near_sorted[0][0] if near_sorted else None
best_agg   = near_sorted[0][2] if near_sorted else {"avg_recall":0.0,"avg_sel_rate":0.0,"avg_selected":0.0}

# === Terminal Output (compact) ===
print(f"\n📚 All parameter combinations (sorted) — total {len(results_sorted)} combos:")
for rank, item in enumerate(results_sorted, 1):
    (a, b, k), _per, agg = item
    print(f"#{rank} a={a}, b={b}, k={k} | "
          f"avg_recall={agg['avg_recall']:.2f}% | "
          f"avg_sel_rate={agg['avg_sel_rate']:.2f}% | "
          f"avg_selected={agg['avg_selected']:.1f}")
    print()

print("\n🏆 Selected (near-optimal on avg_recall within ±{:.2f}pp; minimal avg_sel_rate):".format(EPS))
if best_combo:
    print(f"   alpha={best_combo[0]}, beta={best_combo[1]}, k={best_combo[2]} | "
          f"AVG Recall={best_agg['avg_recall']:.2f}% | "
          f"AVG SelRate={best_agg['avg_sel_rate']:.2f}% | "
          f"AVG Selected={best_agg['avg_selected']:.1f}")
else:
    print("   No combination found.")

# === CSV Output (without R-Prec and SCORE) ===
csv_path = "grid_results.csv"
proj_names = list(proj_caches.keys())

# Header
header = [
    "rank", "alpha", "beta", "k",
    "avg_recall", "avg_sel_rate", "avg_selected"
]
# Per-project headers
for pname in proj_names:
    header += [f"recall[{pname}]", f"sel_rate[{pname}]", f"selected[{pname}]"]

with open(csv_path, "w", newline="", encoding="utf-8") as f:
    writer = csv.writer(f)
    writer.writerow(header)
    for rank, item in enumerate(results_sorted, 1):
        (a, b, k), per, agg = item
        row = [
            rank, a, b, k,
            f"{agg['avg_recall']:.4f}",
            f"{agg['avg_sel_rate']:.4f}",
            f"{agg['avg_selected']:.4f}",
        ]
        # Per-project values in same order as headers
        for idx, pname in enumerate(proj_names):
            row += [
                f"{per['recall'][idx]:.4f}",
                f"{per['sel_rate'][idx]:.4f}",
                f"{per['selected'][idx]:.4f}",
            ]
        writer.writerow(row)

print(f"\n📝 CSV saved to: {csv_path}")
