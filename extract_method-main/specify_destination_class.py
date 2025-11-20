import networkx as nx
from collections import defaultdict

GENERIC_CLASSES = {"Error", "Exception", "Logger", "Log", "Utils", "Utility", "Common", "String", "Math"}

def _is_generic_class(cname: str) -> bool:
    base = cname.split(".")[-1]
    return base in GENERIC_CLASSES or base.lower().endswith(("utils", "helper", "common"))

def _parse_node_name(name):
    parts = name.split("->")
    if len(parts) >= 2:
        return parts[-2], parts[-1]
    return ("", name)


def _collect_indices(internal_graph: nx.Graph, external_graph: nx.Graph):

    class_methods = defaultdict(set)
    method_to_class = {}
    internal_neigh_methods = defaultdict(set)
    external_edges_by_class = defaultdict(lambda: defaultdict(int))

    # Add Methods
    for n, data in internal_graph.nodes(data=True):
        node_name = data.get("name", n)
        cname, mname = _parse_node_name(node_name)
        if node_name not in method_to_class:
            method_to_class[node_name] = cname
            class_methods[cname].add(node_name)


    for n, data in external_graph.nodes(data=True):
        node_name = data.get("name", n)
        cname, mname = _parse_node_name(node_name)
        if node_name not in method_to_class:
            method_to_class[node_name] = cname
            class_methods[cname].add(node_name)

    # Internal Dep
    for u, v in internal_graph.edges():
        u_name = internal_graph.nodes[u].get("name")
        v_name = internal_graph.nodes[v].get("name")
        
        if u_name and v_name:
            internal_neigh_methods[u_name].add(v_name)
            internal_neigh_methods[v_name].add(u_name)

    # External
    for n, data in external_graph.nodes(data=True):
        n_name = data.get("name", n)
        
        if n_name in method_to_class:
            for nb in external_graph.neighbors(n):
                nb_name = external_graph.nodes[nb].get("name")
                if not nb_name:
                    continue

                if nb_name in method_to_class:
                    nb_c, nb_m = _parse_node_name(nb_name)

                    if nb_c:
                        external_edges_by_class[n_name][nb_c] += 1

    return class_methods, method_to_class, internal_neigh_methods, external_edges_by_class

def _count_links_to_class(method_node_name, target_class, internal_neigh_methods, method_to_class):
    cnt = 0
    for nb_name in internal_neigh_methods.get(method_node_name, ()):
        if method_to_class.get(nb_name) == target_class:
            cnt += 1
    return cnt

def _candidate_classes_for_method(method_node_name, method_to_class, external_edges_by_class, include_self=True):

    src = method_to_class[method_node_name]
    cand = set(external_edges_by_class.get(method_node_name, {}).keys())
    if include_self:
        cand.add(src)

    return {c for c in cand if c}

def define_destination_class(graph_data, method_name, class_name, alpha=1.0, beta=1.0):

    internal_graph = graph_data['internal_graph']
    external_graph = graph_data['external_graph']

    method_node_name = None
    target_class_simple_name = class_name
    target_method_signature = method_name

    # Search internal_graph
    for n, data in internal_graph.nodes(data=True):
        node_name = data.get("name", n)
        parts = node_name.split('->')
        if len(parts) >= 2:
            if parts[-2] == target_class_simple_name and parts[-1] == target_method_signature:
                method_node_name = node_name
                break
    
    # Search external_graph
    if method_node_name is None:
        for n, data in external_graph.nodes(data=True):
            node_name = data.get("name", n)
            parts = node_name.split('->')
            if len(parts) >= 2:
                if parts[-2] == target_class_simple_name and parts[-1] == target_method_signature:
                    method_node_name = node_name
                    break

    if method_node_name is None:
        print(f"DEBUG: Could not find node matching [..., {target_class_simple_name}, {target_method_signature}]")
        return None, None


    class_methods, method_to_class, internal_neigh_methods, external_edges_by_class = _collect_indices(
        internal_graph, external_graph
    )

    if method_node_name not in method_to_class:
        print(f"DEBUG: Found node '{method_node_name}' but it's missing from indices.")
        return None, None

    src_class = method_to_class[method_node_name]
    src_size_original = max(1, len(class_methods.get(src_class, [])))

    candidates = _candidate_classes_for_method(method_node_name, method_to_class, external_edges_by_class, include_self=True)
    candidates = {c for c in candidates if c and not _is_generic_class(c)}

    #ُ Score

    links_become_external = _count_links_to_class(
        method_node_name, 
        src_class, 
        internal_neigh_methods, 
        method_to_class
    )

    cohesion_before = links_become_external

    coupling_before = 0
    all_external_links = external_edges_by_class.get(method_node_name, {})
    for target_class, count in all_external_links.items():
        coupling_before += count

    ratio_before = 0.0
    
    ratio_before = (cohesion_before + 1) / (coupling_before + 1)

    total_weighted_loss = beta * links_become_external

    best_score = 0.0 
    best_class = src_class
    best_payload = {
        'name': src_class,
        'score': 0.0,
        'total_gain': 0.0,
        'total_loss': 0.0,
        'sizes': {
            'src': src_size_original,
            'dest': src_size_original
        },
        'method_ratios': {
            'cohesion_coupling_before': ratio_before,
            'cohesion_coupling_after': ratio_before
        }
    }


    for K in candidates:
        
        if K == src_class:
            continue

        src_size_after_move = max(0, src_size_original - 1)

        original_dest_size = len(class_methods.get(K, []))
        dest_size_after_move = original_dest_size + 1
        

        links_become_internal = external_edges_by_class.get(method_node_name, {}).get(K, 0)
        
        total_weighted_gain = alpha * links_become_internal
        
        score = total_weighted_gain - total_weighted_loss
        
        cohesion_after = links_become_internal

        coupling_after = 0
        for target_class, count in all_external_links.items():
            if target_class != K:
                coupling_after += count
        
        coupling_after += links_become_external 

        ratio_after = 0.0
        
        ratio_after = (cohesion_after + 1) / (coupling_after + 1)
        
        if score > best_score:
            best_score = score
            best_class = K
            best_payload = {
                'name': K,
                'score': score,
                'total_gain': total_weighted_gain,
                'total_loss': total_weighted_loss,
                'sizes': {
                    'src': src_size_after_move,
                    'dest': dest_size_after_move
                },
                'method_ratios': {
                    'cohesion_coupling_before': ratio_before,
                    'cohesion_coupling_after': ratio_after
                }
            }

    return best_payload, best_class