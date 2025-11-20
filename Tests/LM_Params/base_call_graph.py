import networkx as nx
from networkx.algorithms.centrality.closeness import closeness_centrality


def add_edge_with_nodes(graph, caller_name, callee_name, node_id, name_to_id):
    caller_num = name_to_id.get(caller_name)
    callee_num = name_to_id.get(callee_name)

    if caller_num is None:
        caller_num = node_id
        graph.add_node(caller_num, name=caller_name)
        name_to_id[caller_name] = caller_num
        node_id += 1

    if callee_num is None:
        callee_num = node_id
        graph.add_node(callee_num, name=callee_name)
        name_to_id[callee_name] = callee_num
        node_id += 1

    graph.add_edge(caller_num, callee_num)
    return node_id


def parse_method_part(part):
    class_path, method = part.split(':')
    hir_list = class_path.split('.')
    method_signature = method
    hir_list.append(method_signature)
    full_name = '->'.join(hir_list)
    class_name = hir_list[-2].split('$')[0] if '$' in hir_list[-2] else hir_list[-2]
    return full_name, class_name


def calculate_closeness(call_file_path):

	with open(call_file_path, 'r') as call_file:
		call_content = call_file.read()

	call_lines = call_content.split('\n')

	# calls = {}

	internal_g = nx.Graph()
	external_g = nx.Graph()

	node_id = 0

	unique_classes = set() 
	unique_methods = set()

	internal_name_to_id = {}
	external_name_to_id = {}
 

	for line in call_lines:
		if line.startswith('C:') or len(line) < 5:
			continue

		caller_part = line.split(' ')[0][2:]
		callee_part = line.split(' ')[1][3:]
            
		caller_name, caller_class = parse_method_part(caller_part)
		callee_name, callee_class = parse_method_part(callee_part)

		unique_methods.update([caller_name, callee_name])


		if callee_class == caller_class:

			unique_classes.update([caller_class])
		
			node_id = add_edge_with_nodes(internal_g, caller_name, callee_name, node_id, internal_name_to_id)

		else:

			unique_classes.update([caller_class, callee_class])

			node_id = add_edge_with_nodes(external_g, caller_name, callee_name, node_id, external_name_to_id)


	# print(internal_g.number_of_edges())
	# print(external_g.number_of_edges())

	internal_closeness = closeness_centrality(internal_g)
	external_closeness = closeness_centrality(external_g)

	# print('Total Classes : ') 
	# print(len(unique_classes)) 

	# print('Total Methods : ') 
	# print(len(unique_methods)) 

	res = {
		'internal_closeness': internal_closeness,
		'external_closeness': external_closeness,
		'last_id': node_id,
		'internal_graph': internal_g,
		'external_graph': external_g,
		'unique_class_count': len(unique_classes), 
		'unique_classes': unique_classes, 
		'unique_method_count': len(unique_methods), 
		'unique_methods': unique_methods, 
		'internal_name_to_id': internal_name_to_id, 
		'external_name_to_id': external_name_to_id 
	}

	return res
