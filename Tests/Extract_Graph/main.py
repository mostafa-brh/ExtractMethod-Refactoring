import matplotlib.pyplot as plt
from code_graph import *
from extract_refactoring_candidates import *
import os

def plot_method_graph(method_graph, output_filename):
    """Plot and save a method dependency graph."""
    if not method_graph or method_graph.number_of_nodes() == 0:
        print(f"Skipping plot for empty graph: {output_filename}")
        return

    plt.figure(figsize=(16, 16))

    data = [(u, v) for (u, v, d) in method_graph.edges(data=True) if d["weight"] == 2]
    control = [(u, v) for (u, v, d) in method_graph.edges(data=True) if d["weight"] == 1]
    full = [(u, v) for (u, v, d) in method_graph.edges(data=True) if d["weight"] == 3]
    
    pos = nx.spring_layout(method_graph, k=0.5, iterations=50)
    
    # Draw nodes
    nx.draw_networkx_nodes(method_graph, pos, node_size=5000, alpha=0.8, node_color='skyblue')
    
    # Draw control-dependency edges
    nx.draw_networkx_edges(method_graph, pos, edgelist=control, width=2.0, edge_color='black', arrowsize=20)
    
    # Draw data-dependency edges
    nx.draw_networkx_edges(
        method_graph, pos, edgelist=data, width=2.0, alpha=0.6, edge_color="blue", style="dashed", arrowsize=20
    )
    # Draw full-dependency edges
    nx.draw_networkx_edges(
        method_graph, pos, edgelist=full, width=2.0, alpha=0.6, edge_color="green", style="dashed", arrowsize=20
    )
    
    # Draw labels
    labels = {
        node: f"{node}: {data.get('content', '')}"
        for node, data in method_graph.nodes(data=True)
    }
    nx.draw_networkx_labels(method_graph, pos, labels=labels, font_size=8, font_family="sans-serif")
    
    num_nodes = method_graph.number_of_nodes()
    plt.title(f"{output_filename.split('/')[-1]}  |  Nodes: {num_nodes}", size=20)

    plt.axis('off')
    plt.tight_layout()
    plt.savefig(output_filename, dpi=300)
    plt.close()

def get_line_contents(line_numbers, graph):
    result = []
    for index in line_numbers:
        line = graph.nodes[index]['content']
        result.append(line)
    return result

if __name__ == "__main__":

    sample_java_method = """
    public int scan(int x, int y) {
        int s = 0;
        if(x < y){
            s = 10;
        }else if(x > y){
            s = -20;
        }else{
            s = x;
        }
        while (s < 10) s += 1;
    }
    """
    project_name = "my-proj-ast"
    
    print("Parsing code and building graph...")
    graph = get_code_graph(sample_java_method)
    if graph:
        os.makedirs(f'output/graphs/{project_name}', exist_ok=True)
        graph_filename = f'output/graphs/{project_name}/complexMethod.png'
        
        print(f"\nPlotting graph ({graph.number_of_nodes()} nodes)...")
        try:
            plot_method_graph(graph, graph_filename)
        except NameError:
             print(f"Skipping plot: 'plot_method_graph' is not defined in this context.")
             print(f"Graph object is available. Nodes: {graph.nodes(data=True)}")
        except Exception as e:
             print(f"Error during plotting: {e}")

        print("Calculating modularity")
        communities, modularity_score = calculate_modularity(graph)
        print(f"Modularity: {modularity_score}")
        adjacency_matrix = get_adjacency_matrix(graph)
        print("Matrix :")
        print(adjacency_matrix)

        if(modularity_score > 0):
            print("Degrees :")
            in_deg, out_deg = get_degrees_directed(adjacency_matrix)
            print("In-degree :", in_deg)
            print("Out-degree:", out_deg)

            starting_points = get_starting_points(adjacency_matrix, in_deg, out_deg)
            print("Starting Points :")
            print(starting_points)
            for starting in starting_points:
                sub_graph, input_dependency, return_dependency = get_sub_graph(graph, starting, adjacency_matrix)
                if sub_graph is not None:
                    print(f"START Point: {starting}")
                    print(f"Sub Graph: {sub_graph}")
                    print(f"Input Dep: {input_dependency}")
                    print(f"Return Dep: {return_dependency}")
                    mylist = get_refactoring_json_data(graph, sub_graph, input_dependency, return_dependency)

                    print(f"List: {mylist}")
                    print(f"Len Return: {len(mylist['output_variable_names'])}")
                    print("------------------------------")

    else:
        print("Failed to generate graph.")