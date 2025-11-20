import networkx as nx
import numpy as np

try:
    import community as community_louvain
except ImportError:
    print("\n[Error] 'python-louvain' package not found.")
    print("Please install it first: pip install python-louvain")
    exit()
    

def calculate_modularity(graph):
    G_undirected = graph.to_undirected()
    try:
        partition_dict = community_louvain.best_partition(G_undirected, weight='weight')
        modularity_score = community_louvain.modularity(partition_dict, G_undirected, weight='weight')

        communities_map = {}
        for node, comm_id in partition_dict.items():
            if comm_id not in communities_map:
                communities_map[comm_id] = set()
            communities_map[comm_id].add(node)
        communities = list(communities_map.values())

    except Exception as e:
        print(f"Could not calculate modularity: {e}")

    return len(communities), modularity_score


def refactor_is_possible(modularity, constructor):
    if modularity > 0 and not constructor:
        return True
    return False


def get_candidate_refactorings(candidate_functions):
    function_refactoring_res = []
    for function in candidate_functions:
        graph = function["graph"]
        if graph is not None:
            communities, modularity_score = calculate_modularity(graph)
        is_constructor = function["is_constructor"]
        
        if(refactor_is_possible(modularity_score, is_constructor)):
             function_refactoring_res.append(function)
             
    return function_refactoring_res


def get_adjacency_matrix(graph):
	matrix = nx.to_numpy_array(graph)
	col = matrix[:, 0]
	col[col == 1] = 0
	col[col == 3] = 2
	matrix[:, 0] = col
	return matrix

def get_degrees_directed(adjacency_matrix: np.ndarray):
    in_degree = np.count_nonzero(adjacency_matrix, axis=0)
    out_degree = np.count_nonzero(adjacency_matrix, axis=1)
    
    return in_degree, out_degree

def get_starting_points(adjacency_matrix: np.ndarray, in_deg, out_deg) -> list[int]:
    """Return all nodes that are not control-dependent on others (except node 0)."""
    starting_points = []
    rows, cols = adjacency_matrix.shape
    for i in range(rows):
        if i == 0:
            continue
        has_control = any(
            (adjacency_matrix[i, j] in (1, 3)) and j != 0
            for j in range(cols)
        )
        if not has_control and in_deg[i] >= 1:
            starting_points.append(i)

    return starting_points

def get_sub_graph(graph, starting_point, adjacency_matrix):
    shape = adjacency_matrix.shape
    TOTAL_NODES = shape[0]
    BEAM_WIDTH = 3  # Beam width (K)

    # --- Core engine: executes your phase-1 & phase-2 logic on a given seed set ---
    def _calculate_subgraph_state(start_nodes_set, adj_matrix, matrix_shape):

        stack = list(start_nodes_set)
        extracted_lines = set(start_nodes_set)
        input_dependency = set()
        return_dependency = set()
        
        # Helper:
        # A node can be safely absorbed if it has no in/out deps to nodes outside 'extracted'.
        def check_node_dependencies(node, adj_matrix, extracted, matrix_shape):
            # Outgoing deps
            for j in range(matrix_shape[1]):
                if adj_matrix[node][j] != 0 and j not in extracted:
                    return False
            # Incoming deps
            for i in range(matrix_shape[0]):
                if adj_matrix[i][node] != 0 and i not in extracted:
                    return False
            return True

        # Phase 1: grow the nucleus (original stack iteration with control/data rules)
        processed_in_stack = set(start_nodes_set)  # avoid re-enqueue
        current_index = 0
        while current_index < len(stack):
            line = stack[current_index]
            current_index += 1

            # Follow outgoing edges from 'line'
            for j in range(matrix_shape[1]):
                # External Control Dep (1 or 3) expands the region
                if adj_matrix[line][j] == 1 or adj_matrix[line][j] == 3:
                    if j not in extracted_lines:
                        extracted_lines.add(j)
                        if j not in processed_in_stack:
                            stack.append(j)
                            processed_in_stack.add(j)
                # External Data Dep (2 or 3) marks as input dep (do not expand)
                if adj_matrix[line][j] == 2 or adj_matrix[line][j] == 3:
                    if j not in extracted_lines:
                        input_dependency.add(j)

            # Follow incoming edges to 'line'
            for i in range(matrix_shape[0]):
                # Internal Control Dep (1 or 3) expands the region
                if adj_matrix[i][line] == 1 or adj_matrix[i][line] == 3:
                    if i not in extracted_lines:
                        extracted_lines.add(i)
                        if i not in processed_in_stack:
                            stack.append(i)
                            processed_in_stack.add(i)
                # Internal Data Dep (2 or 3) marks as return dep (do not expand)
                if adj_matrix[i][line] == 2 or adj_matrix[i][line] == 3:
                    if i not in extracted_lines:
                        return_dependency.add(i)

        # Remove anything already extracted from the input/return dep sets
        input_dependency -= extracted_lines
        return_dependency -= extracted_lines

        # Phase 2: iterative cleanup — absorb nodes that have no outside deps
        moved_nodes_in_pass = True
        if len(extracted_lines) > (1/2 * TOTAL_NODES):
            moved_nodes_in_pass = False
    
        while moved_nodes_in_pass:
            moved_nodes_in_pass = False
            
            # Try to absorb from input_dependency
            nodes_to_move_from_input = set()
            for node in input_dependency:
                if check_node_dependencies(node, adj_matrix, extracted_lines, matrix_shape):
                    nodes_to_move_from_input.add(node)
            if nodes_to_move_from_input:
                input_dependency -= nodes_to_move_from_input
                extracted_lines.update(nodes_to_move_from_input)
                moved_nodes_in_pass = True

            # Try to absorb from return_dependency
            nodes_to_move_from_return = set()
            for node in return_dependency:
                if check_node_dependencies(node, adj_matrix, extracted_lines, matrix_shape):
                    nodes_to_move_from_return.add(node)
            if nodes_to_move_from_return:
                return_dependency -= nodes_to_move_from_return
                extracted_lines.update(nodes_to_move_from_return)
                moved_nodes_in_pass = True

        return extracted_lines, input_dependency, return_dependency
    
    # --- Beam-search helpers ---

    def _calculate_links(node, adj_matrix, matrix_shape, current_extracted):
        """
        Count the number of edges for 'node' that go inside vs. outside the current extracted set.
        Self-links are ignored in 'outside' counting.
        """
        links_inside = 0
        links_outside = 0
        
        # Outgoing edges
        for j in range(matrix_shape[1]):
            if adj_matrix[node][j] != 0:
                if j in current_extracted:
                    links_inside += 1
                elif j != node:
                    links_outside += 1
        
        # Incoming edges
        for i in range(matrix_shape[0]):
            if adj_matrix[i][node] != 0:
                if i in current_extracted:
                    links_inside += 1
                elif i != node:
                    links_outside += 1
                    
        return links_inside, links_outside

    def _check_vip_return(node, adj_matrix, matrix_shape, new_extracted_lines):
        """
        Priority rule for return deps:
        A return node is VIP if no external (outside) node consumes its data (2 or 3 into 'node').
        """
        for i in range(matrix_shape[0]):
            if i not in new_extracted_lines:
                if adj_matrix[i][node] == 2 or adj_matrix[i][node] == 3:
                    return False
        return True

    def _get_sort_key(node, is_from_return, links_inside, links_outside, new_extracted, adj_matrix, matrix_shape):
        """
        Sorting key for candidate expansion:
          1) VIP return nodes first,
          2) larger (inside - outside) first,
          3) larger inside-links first.
        """
        is_vip = False
        if is_from_return:
            is_vip = _check_vip_return(node, adj_matrix, matrix_shape, new_extracted)
        
        diff = links_inside - links_outside
        links = links_inside
        return (not is_vip, -diff, -links)

    # --- Beam-search main loop ---

    initial_extracted, initial_input, initial_return = _calculate_subgraph_state(
        {starting_point}, adjacency_matrix, shape
    )
    
    if len(initial_extracted) > (2/3 * TOTAL_NODES):
        return None, None, None
    
    current_beam = [(initial_extracted, initial_input, initial_return)]
    seen_states = {frozenset(initial_extracted)}  # avoid revisiting identical extracted sets

    while True:
        all_possible_next_states = []
        
        # Generate candidate next states by trying each input/return dep as a one-step expansion
        for (current_extracted, current_input, current_return) in current_beam:
            candidates_to_check = []
            for node in current_input:
                candidates_to_check.append((node, False))  # from input set
            for node in current_return:
                candidates_to_check.append((node, True))   # from return set

            for (node, is_from_return) in candidates_to_check:
                # Heuristic filter: expand only if it increases internal cohesion
                links_inside, links_outside = _calculate_links(node, adjacency_matrix, shape, current_extracted)
                if links_inside < links_outside:
                    continue
                
                # Simulate adding the node and recomputing subgraph state
                start_nodes_for_sim = current_extracted.union({node})
                new_extracted, new_input, new_return = _calculate_subgraph_state(
                    start_nodes_for_sim, adjacency_matrix, shape
                )
                
                # Global constraints to avoid over-expansion and multiple returns
                if len(new_extracted) > (1/2 * TOTAL_NODES):
                    continue
                if len(new_return) > 1:
                    continue
                    
                frozen_new_extracted = frozenset(new_extracted)
                if frozen_new_extracted in seen_states:
                    continue
                    
                sort_key = _get_sort_key(
                    node, is_from_return, links_inside, links_outside, 
                    new_extracted, adjacency_matrix, shape
                )
                
                new_state = (new_extracted, new_input, new_return)
                all_possible_next_states.append((sort_key, new_state, frozen_new_extracted))

        if not all_possible_next_states:
            break

        # Sort by the multi-criteria key; keep top-K (beam width)
        all_possible_next_states.sort(key=lambda x: x[0])

        new_beam = []
        new_seen_states = set()  # states added in this round only
        
        for (sort_key, state, frozen_state) in all_possible_next_states:
            if frozen_state not in seen_states and frozen_state not in new_seen_states:
                new_beam.append(state)
                new_seen_states.add(frozen_state)
            if len(new_beam) == BEAM_WIDTH:
                break
                
        if not new_beam:
            break
            
        current_beam = new_beam
        seen_states.update(new_seen_states)

    # --- Final selection: prefer larger extracts with ≤1 return dependency ---
    best_state = None
    best_score = -1 

    for (extracted, input_dep, return_dep) in current_beam:
        values = get_refactoring_json_data(graph, extracted, input_dep, return_dep)
        return_len = len(values['output_variable_names'])
        if len(extracted) >= 5 and return_len <= 1:
            if len(extracted) > best_score:
                best_score = len(extracted)
                best_state = (extracted, input_dep, return_dep)
        values = []

    if best_state:
        final_extracted, final_input, final_return = best_state
        return sorted(list(final_extracted)), sorted(list(final_input)), sorted(list(final_return))
    
    return None, None, None

def in_same_subgraph(node1, node2, sub_graph):
	if node1 in sub_graph and node2 in sub_graph:
		return 1
	return -1

def rank_refactoring_candidates(graph, candidate, adjacency_matrix):
	total_edges = graph.size()
	shape = adjacency_matrix.shape
	subgraph = candidate["extracted_lines"]
     
	Q = 0
	for i in range(shape[0]):
		for j in range(shape[1]):
			ki = graph.degree[i]
			kj = graph.degree[j]
			tmp = (adjacency_matrix[i][j]-((ki*kj)/(2*total_edges))) * in_same_subgraph(i,j, subgraph)
			Q += tmp / (2*total_edges)

	return Q

def get_ranked_extracts(method):
	possible_extracts = []
	graph = method["graph"]
	adjacency_matrix = get_adjacency_matrix(graph)
	in_deg, out_deg = get_degrees_directed(adjacency_matrix)
	starting_points = get_starting_points(adjacency_matrix, in_deg, out_deg)
	all_found_results = set()
	for starting in starting_points:
		sub_graph, input_dependency, return_dependency = get_sub_graph(graph, starting, adjacency_matrix)
		if sub_graph is not None:
			result_tuple = (
				tuple(sub_graph), 
				tuple(input_dependency), 
				tuple(return_dependency)
			)
			if result_tuple not in all_found_results:
				possible_extracts.append({
					"extracted_lines": sorted(list(sub_graph)),
					"input_dependency": sorted(list(input_dependency)),
					"return_dependency": sorted(list(return_dependency))
				})
				all_found_results.add(result_tuple)
                          
	# Rank
	ranked_extracts = []
	for subgraph in possible_extracts:
		rankescore = rank_refactoring_candidates(graph, subgraph, adjacency_matrix)
		ranked_extracts.append({
				"extracted_lines": subgraph["extracted_lines"],
				"input_dependency": subgraph["input_dependency"],
				"return_dependency": subgraph["return_dependency"],
				"rank_score": rankescore
		})
    
	ranked_extracts = sorted(ranked_extracts, key=lambda x: (-x["rank_score"], -len(x["extracted_lines"]), len(x["return_dependency"])))
	return ranked_extracts


def get_refactoring_json_data(graph, extracted_lines, input_dependency, return_dependency):
    """
    This helper function takes the list of nodes from the graph
    and converts them into the JSON format required for code reconstruction.
    """
    
    # Find internal nodes ---
    extractable_code_snippets = []
    all_defs_inside = set()
    all_uses_inside = set()
    
    for node_id in extracted_lines:
        if node_id == 0: continue
        graph_node = graph.nodes[node_id].get('graph_node')
        if graph_node:
            extractable_code_snippets.append(graph_node.content)
            all_defs_inside.update(graph_node.defs)
            all_uses_inside.update(graph_node.uses)

    # Find input variables ---
    all_vars_defined_by_inputs = set()
    for node_id in input_dependency:
        graph_node = graph.nodes[node_id].get('graph_node')
        if graph_node:
            all_vars_defined_by_inputs.update(graph_node.defs)
            
    input_variable_names = list(all_vars_defined_by_inputs.intersection(all_uses_inside))

    # Find output (return) variables ---
    all_vars_used_by_returns = set()
    for node_id in return_dependency:
        graph_node = graph.nodes[node_id].get('graph_node')
        if graph_node:
            all_vars_used_by_returns.update(graph_node.uses)

    output_variable_names = list(all_defs_inside.intersection(all_vars_used_by_returns))

    return {
        "extractable_nodes_numbers": extracted_lines,
        "extractable_code_snippets": extractable_code_snippets,
        "input_variable_names": input_variable_names,
        "output_variable_names": output_variable_names
    }