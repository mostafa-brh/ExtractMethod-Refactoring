import matplotlib.pyplot as plt
from code_graph import *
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

if __name__ == "__main__":

    sample_java_method = """
    public int scan(int n) {
        int s = 0;
        for (int i = 0; i < n; i++) {
            if (i < 0) {
                break;
            }
            if (i % 2 == 0) {
                continue;
            }
            s = s + i;
        }
        return s;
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
    else:
        print("Failed to generate graph.")