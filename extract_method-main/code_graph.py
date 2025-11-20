import javalang
import javalang.tree
import networkx as nx
import matplotlib.pyplot as plt
from typing import Dict, List, Any, Optional, Set, Tuple, Iterable

# Weights for edges in the Program Dependence Graph (PDG)
CONTROL_DEP_WEIGHT = 1
DATA_DEP_WEIGHT = 2

# Upper bound for fixed-point iteration in loops (safety limit)
MAX_LOOP_ITERATIONS = 10

# Mapping: variable -> set of GraphNode definitions currently reaching a point
DataFlowState = Dict[str, Set['GraphNode']]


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
    nx.draw_networkx_nodes(method_graph, pos, node_size=1000, node_color='skyblue')
    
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
    nx.draw_networkx_labels(method_graph, pos, font_size=12, font_family="sans-serif")
    
    num_nodes = method_graph.number_of_nodes()
    plt.title(f"{output_filename.split('/')[-1]}  |  Nodes: {num_nodes}", size=20)

    plt.axis('off')
    plt.tight_layout()
    plt.savefig(output_filename, dpi=300)
    plt.close()


class GraphNode:
    """Lightweight holder for a PDG node: id, raw text content, original AST node, and def/use sets."""

    def __init__(self, node_id: int, content: str, ast_node: Any):
        self.id = node_id
        self.content = content
        self.ast_node = ast_node
        self.defs: Set[str] = set()
        self.uses: Set[str] = set()

    def __repr__(self) -> str:
        return f'({self.id}: {self.content})'


class CodeGraphBuilder:
    """Builds a Program Dependence Graph (PDG) from a single Java method using javalang + networkx."""

    def __init__(self):
        self.graph = nx.DiGraph()
        self.node_counter = 0
        self.ast_to_graph_node: Dict[Any, GraphNode] = {}

    def _get_new_id(self) -> int:
        """Return a fresh incremental integer id for a new graph node."""
        new_id = self.node_counter
        self.node_counter += 1
        return new_id

    def _add_node(self, ast_node: Any, content: Optional[str]=None) -> GraphNode:
        """Add (or reuse) a GraphNode for the given AST node and attach it to the graph."""
        if ast_node in self.ast_to_graph_node:
            return self.ast_to_graph_node[ast_node]
        node_id = self._get_new_id()
        if content is None:
            content = self._get_node_content(ast_node)
        graph_node = GraphNode(node_id, content, ast_node)
        self.ast_to_graph_node[ast_node] = graph_node
        self.graph.add_node(node_id, content=content, graph_node=graph_node)
        return graph_node

    def _deepcopy_defs(self, defs: DataFlowState) -> DataFlowState:
        """Shallow-deep copy the reaching-definitions mapping (sets are copied)."""
        return {k: set(v) for k, v in defs.items()}

    def _add_control_dependency(self, control_node: GraphNode, governed_node: GraphNode):
        """Add/merge a control-dependency edge governed_node -> control_node."""
        if control_node.id != governed_node.id:
            u, v = governed_node.id, control_node.id
            current_weight = 0
            if self.graph.has_edge(u, v):
                current_weight = self.graph.edges[u, v].get('weight', 0)
            
            new_weight = current_weight | CONTROL_DEP_WEIGHT
            
            self.graph.add_edge(u, v, weight=new_weight)

    def _add_data_dependency(self, from_node: GraphNode, to_node: GraphNode):
        """Add/merge a data-dependency edge from use/def to its reaching definition."""
        if from_node.id != to_node.id:
            u, v = from_node.id, to_node.id
            current_weight = 0
            if self.graph.has_edge(u, v):
                current_weight = self.graph.edges[u, v].get('weight', 0)

            new_weight = current_weight | DATA_DEP_WEIGHT

            self.graph.add_edge(u, v, weight=new_weight)

    def _register_use(self, var_name: str, use_node: GraphNode, current_defs: DataFlowState):
        """Record a variable use and connect it to all currently reaching definitions."""
        if not var_name:
            return
        use_node.uses.add(var_name)
        reaching_defs = current_defs.get(var_name, set())
        for def_node in reaching_defs:
            self._add_data_dependency(use_node, def_node)

    def _merge_definitions(self, *def_states: DataFlowState) -> DataFlowState:
        """Union of multiple reaching-defs states (used when joining control-flow)."""
        merged: DataFlowState = {}
        all_vars: Set[str] = set()
        for state in def_states:
            if state:
                all_vars.update(state.keys())
        for var in all_vars:
            merged_defs_for_var: Set[GraphNode] = set()
            for state in def_states:
                if state:
                    merged_defs_for_var.update(state.get(var, set()))
            merged[var] = merged_defs_for_var
        return merged

    def _lhs_var_names(self, lhs: Any) -> Set[str]:
        """Extract variable names from an LHS form (covers members, arrays, nested forms)."""
        names: Set[str] = set()
        if lhs is None:
            return names
        if isinstance(lhs, javalang.tree.MemberReference):
            if lhs.member:
                names.add(lhs.member)
            elif isinstance(lhs.qualifier, str) and (not lhs.member):
                names.add(lhs.qualifier)
            return names
        if isinstance(lhs, javalang.tree.ArraySelector):
            names |= self._lhs_var_names(lhs.primary)
            return names
        if isinstance(lhs, str):
            names.add(lhs)
            return names
        for attr in ('primary', 'expressionl', 'operandl', 'qualifier'):
            if hasattr(lhs, attr):
                names |= self._lhs_var_names(getattr(lhs, attr))
        if not names and hasattr(lhs, 'name') and isinstance(lhs.name, str):
            names.add(lhs.name)
        return names

    def _are_defs_equal(self, defs1: DataFlowState, defs2: DataFlowState) -> bool:
        """Structural equality check for reaching-defs states (used for loop fixpoint)."""
        if defs1.keys() != defs2.keys():
            return False
        for var in defs1:
            if defs1[var] != defs2[var]:
                return False
        return True

    def _get_node_content(self, node: Any) -> str:
        """Render a concise human-readable label for a Java AST node."""
        if isinstance(node, javalang.tree.IfStatement):
            return f'if ({self._get_node_content(node.condition)})'
        if isinstance(node, javalang.tree.ForStatement):
            c = node.control
            if isinstance(c, javalang.tree.ForControl):
                init = self._get_node_content(c.init) if c and c.init else ''
                cond = self._get_node_content(c.condition) if c and c.condition else ''
                update = self._get_node_content(c.update) if c and c.update else ''
                return f'for ({init}; {cond}; {update})'
            elif isinstance(c, javalang.tree.EnhancedForControl):
                var = 'var'
                if hasattr(c, 'var') and c.var:
                    type_name = getattr(getattr(c.var, 'type', None), 'name', '')
                    var_name = '?'
                    if hasattr(c.var, 'declarators') and c.var.declarators:
                        var_name = getattr(c.var.declarators[0], 'name', '?')
                    var = f'{type_name} {var_name}'
                
                iterable = self._get_node_content(c.iterable) if c.iterable else 'iterable'
                return f'for ({var} : {iterable})'
            else:
                return 'for (...)'
        if isinstance(node, javalang.tree.WhileStatement):
            return f'while ({self._get_node_content(node.condition)})'
        
        if isinstance(node, javalang.tree.DoStatement):
            return f'do while ({self._get_node_content(node.condition)})'
            
        if isinstance(node, javalang.tree.SwitchStatement):
            expr = self._get_node_content(node.expression)
            return f'switch ({expr})'
        if isinstance(node, javalang.tree.SwitchStatementCase):
            if node.case:
                return f'case {self._get_node_content(node.case)}:'
            else:
                return 'default:'
        if isinstance(node, javalang.tree.ReturnStatement):
            return f'return {self._get_node_content(node.expression)}'
        if isinstance(node, javalang.tree.Assignment):
            op = node.type
            left = self._get_node_content(node.expressionl) if hasattr(node, 'expressionl') else '?'
            right = self._get_node_content(node.value)
            return f'{left} {op} {right}'
            
        if isinstance(node, javalang.tree.LocalVariableDeclaration):
            parts = []
            tname = getattr(node.type, 'name', str(node.type))
            for d in node.declarators:
                if d.initializer:
                    init_content = self._get_node_content(d.initializer)
                    parts.append(f'{d.name} = {init_content}')
                else:
                    parts.append(d.name)
            return f'{tname} ' + ', '.join(parts)
        if isinstance(node, javalang.tree.VariableDeclaration):
            parts = []
            tname = getattr(node.type, 'name', str(node.type))
            for d in node.declarators:
                if d.initializer:
                    init_content = self._get_node_content(d.initializer)
                    parts.append(f'{d.name} = {init_content}')
                else:
                    parts.append(d.name)
            return f'{tname} ' + ', '.join(parts)    
        if isinstance(node, javalang.tree.VariableDeclarator):
            if node.initializer:
                init_content = self._get_node_content(node.initializer)
                return f'{node.name} = {init_content}'
            else:
                return f'{node.name}'
                
        if isinstance(node, javalang.tree.MemberReference):
            prefix = ''.join(node.prefix_operators) if hasattr(node, 'prefix_operators') and node.prefix_operators else ''
            postfix = ''.join(node.postfix_operators) if hasattr(node, 'postfix_operators') and node.postfix_operators else ''
            base_name = ""
            if node.qualifier:
                if node.member is None:
                    base_name = node.qualifier
                else:
                    base_name = f'{node.qualifier}.{node.member}'
            else:
                base_name = node.member
            return f'{prefix}{base_name}{postfix}'
            
        if isinstance(node, javalang.tree.MethodInvocation):
            name = node.member or 'call'
            args_content = self._get_node_content(node.arguments)
            if args_content == '[]':  
                args_content = ''
            return f'{name}({args_content})'
            
        if isinstance(node, javalang.tree.Literal):
            prefix = ''.join(node.prefix_operators) if hasattr(node, 'prefix_operators') and node.prefix_operators else ''
            postfix = ''.join(node.postfix_operators) if hasattr(node, 'postfix_operators') and node.postfix_operators else ''
            return f'{prefix}{node.value}{postfix}'
        if isinstance(node, javalang.tree.BinaryOperation):
            l = self._get_node_content(node.operandl)
            r = self._get_node_content(node.operandr)
            return f'{l} {node.operator} {r}'
        if hasattr(javalang.tree, 'TernaryExpression') and isinstance(node, javalang.tree.TernaryExpression):
            condition_str = self._get_node_content(node.condition)
            if_true_str = self._get_node_content(node.if_true)
            if_false_str = self._get_node_content(node.if_false)
            return f'{condition_str} ? {if_true_str} : {if_false_str}'
        if isinstance(node, (list, tuple)):
            return ', '.join((self._get_node_content(x) for x in node)) if node else '[]'
        if isinstance(node, javalang.tree.StatementExpression):
            return self._get_node_content(node.expression)
            
        if isinstance(node, javalang.tree.TryStatement):
            res = 'try'
            if node.resources:
                resources_content = self._get_node_content(node.resources)
                if resources_content == '[]':
                    resources_content = ''
                res += f' ({resources_content})'
            if node.finally_block:
                res += ' finally'
            return res
            
        if hasattr(javalang.tree, 'TryResource') and isinstance(node, javalang.tree.TryResource):
             type_name = getattr(node.type, 'name', str(node.type))
             return f'{type_name} {node.name}'
             
        if isinstance(node, javalang.tree.CatchClause):
            param = node.parameter.name if node.parameter else 'ex'
            return f'catch ({param})'
        if isinstance(node, javalang.tree.BreakStatement):
            return 'break'
        if isinstance(node, javalang.tree.ContinueStatement):
            return 'continue'
        if node is None:
            return 'null'
        if isinstance(node, str):
            return node
        if hasattr(node, 'name') and isinstance(node.name, str):
            return node.name
        return type(node).__name__

    def build(self, method_source: str, class_name: str = "DummyClass") -> Optional[nx.DiGraph]:
        """Parse the Java method, seed parameter definitions, and traverse the AST to construct the PDG."""
        try:

            full_code = f'class {class_name} {{ {method_source} }}'
            tree = javalang.parse.parse(full_code)

            method_node = tree.types[0].body[0]

            param_strings = []

            if hasattr(method_node, 'parameters'):
                for param in method_node.parameters:
                    param_type = getattr(param.type, 'name', 'Object')
                    param_strings.append(f'{param_type} {param.name}')
            
            params_str = ', '.join(param_strings)
            method_name = method_node.name
            
            method_signature = ""
            
            # Check if it's a MethodDeclaration (has return_type)
            if isinstance(method_node, javalang.tree.MethodDeclaration):
                return_type = "void" # Default
                if method_node.return_type and hasattr(method_node.return_type, 'name'):
                    return_type = method_node.return_type.name
                method_signature = f'START: {return_type} {method_name}({params_str})'
                
            # Check if it's a ConstructorDeclaration (NO return_type)
            elif isinstance(method_node, javalang.tree.ConstructorDeclaration):
                method_signature = f'START: {method_name}({params_str})'
                
            else:
                # Fallback for other types like static blocks (rare)
                method_signature = f'START: {method_name}'

            # Create START node and mark parameters as defined there
            method_graph_node = self._add_node(method_node, content=method_signature)
            initial_defs: DataFlowState = {}
            
            # Re-check for parameters to populate initial_defs
            if hasattr(method_node, 'parameters'):
                for param in method_node.parameters:
                    initial_defs[param.name] = {method_graph_node}
                    method_graph_node.defs.add(param.name)

            # Traverse the method body if present
            if method_node.body:
                self.traverse(
                    method_node.body,
                    parent_graph_node=method_graph_node,
                    control_node=method_graph_node,
                    current_defs=initial_defs
                )
            return self.graph
        except Exception as e:
            print(f'Error parsing Java code: {e}')
            print("*******************")
            print(full_code)
            print("*******************")
            return None

    def traverse(self, node: Any, parent_graph_node: GraphNode, control_node: Optional[GraphNode], current_defs: DataFlowState, _prior_if_conditions: Optional[List[Any]] = None) -> DataFlowState:
        """Walk statements/expressions, maintain reaching definitions, and add control/data-dependency edges."""
        # Handle lists of statements
        if isinstance(node, (list, tuple)):
            defs_in_progress = current_defs
            for statement in node:
                defs_in_progress = self.traverse(statement, parent_graph_node, control_node, defs_in_progress)
            return defs_in_progress

        if node is None:
            return current_defs

        current_graph_node: Optional[GraphNode] = None
        new_defs = self._deepcopy_defs(current_defs)

        # --- IF ---
        if isinstance(node, javalang.tree.IfStatement):
            # Create a node for the 'if' statement
            condition_node = self._add_node(node)
            current_graph_node = condition_node

            # Add data dependencies from the condition expression
            self.find_uses_in_expression(node.condition, condition_node, current_defs)
            
            # If this is an 'else if', add dependencies to all prior conditions
            if _prior_if_conditions:
                for prior_cond in _prior_if_conditions:
                    self.find_uses_in_expression(prior_cond, condition_node, current_defs)

            # Add control dependency from the parent to this 'if'
            if control_node:
                self._add_control_dependency(control_node, condition_node)

            # --- THEN branch ---
            # Statements inside 'then' depend only on this 'if'
            defs_after_then = current_defs
            if node.then_statement:
                defs_after_then = self.traverse(
                    node.then_statement, 
                    condition_node, 
                    condition_node, 
                    current_defs, 
                    _prior_if_conditions=None  # reset condition chain
                )

            # --- ELSE branch ---
            # Combine previous and current conditions for 'else' or 'else if'
            all_conditions_for_else = (_prior_if_conditions or []) + [node.condition]
            
            defs_after_else = current_defs
            if node.else_statement:
                # Check if this is an 'else if' or a pure 'else'
                if isinstance(node.else_statement, javalang.tree.IfStatement):
                    # 'else if' → pass the accumulated conditions
                    defs_after_else = self.traverse(
                        node.else_statement, 
                        condition_node, 
                        condition_node, 
                        current_defs, 
                        _prior_if_conditions=all_conditions_for_else
                    )
                else:
                    # 'else' → create a new graph node
                    else_graph_node = self._add_node(node.else_statement, content='else')
                    
                    # Add control dependency from the 'if' node to 'else'
                    self._add_control_dependency(condition_node, else_graph_node)
                    
                    # The 'else' node depends on all previous conditions (all must be false)
                    for cond in all_conditions_for_else:
                        self.find_uses_in_expression(cond, else_graph_node, current_defs)
                    
                    # Traverse statements inside 'else'
                    defs_after_else = self.traverse(
                        node.else_statement, 
                        else_graph_node, 
                        else_graph_node, 
                        current_defs,
                        _prior_if_conditions=None  # reset condition chain
                    )

            # Keep previous behavior: output defs remains the same as input
            new_defs = current_defs


        # --- WHILE (fixed-point over header/body) ---
        elif isinstance(node, javalang.tree.WhileStatement):
            while_node = self._add_node(node)
            current_graph_node = while_node
            if control_node:
                self._add_control_dependency(control_node, while_node)

            defs_at_header = current_defs
            defs_after_body_prev = {}
            i = 0
            while i < MAX_LOOP_ITERATIONS:
                i += 1
                defs_for_this_iteration = self._merge_definitions(defs_at_header, defs_after_body_prev)
                self.find_uses_in_expression(node.condition, while_node, defs_for_this_iteration)
                defs_after_body_new = defs_for_this_iteration
                if node.body:
                    defs_after_body_new = self.traverse(node.body, while_node, while_node, defs_for_this_iteration)
                if self._are_defs_equal(defs_after_body_new, defs_after_body_prev):
                    break
                defs_after_body_prev = defs_after_body_new
            new_defs = defs_at_header

        # --- DO-WHILE (evaluate condition after body in the iteration) ---
        elif isinstance(node, javalang.tree.DoStatement):
            do_node = self._add_node(node)
            current_graph_node = do_node
            if control_node:
                self._add_control_dependency(control_node, do_node)

            defs_at_loop_entry = self._deepcopy_defs(current_defs)
            defs_after_body_prev = {}

            i = 0
            while i < MAX_LOOP_ITERATIONS:
                i += 1
                defs_for_this_iteration = self._merge_definitions(defs_at_loop_entry, defs_after_body_prev)
                defs_after_body_new = defs_for_this_iteration
                if node.body:
                    defs_after_body_new = self.traverse(node.body, do_node, do_node, defs_for_this_iteration)

                # do-while condition checked after body
                self.find_uses_in_expression(node.condition, do_node, defs_after_body_new)

                if self._are_defs_equal(defs_after_body_new, defs_after_body_prev):
                    break
                defs_after_body_prev = defs_after_body_new

            new_defs = defs_after_body_prev

        # --- FOR (classic and enhanced) with fixed-point iteration ---
        elif isinstance(node, javalang.tree.ForStatement):
            for_node = self._add_node(node)
            current_graph_node = for_node
            if control_node:
                self._add_control_dependency(control_node, for_node)
            c = node.control

            # Traditional for(init; cond; update)
            if isinstance(c, javalang.tree.ForControl):
                defs_after_init = current_defs
                if c.init:
                    defs_after_init = self.traverse(c.init, for_node, for_node, current_defs)

                defs_at_header = defs_after_init
                defs_after_update_prev = {}
                i = 0
                while i < MAX_LOOP_ITERATIONS:
                    i += 1
                    defs_for_this_iteration = self._merge_definitions(defs_at_header, defs_after_update_prev)
                    if c.condition:
                        self.find_uses_in_expression(c.condition, for_node, defs_for_this_iteration)
                    defs_after_body = defs_for_this_iteration
                    if node.body:
                        defs_after_body = self.traverse(node.body, for_node, for_node, defs_for_this_iteration)
                    defs_after_update_new = defs_after_body
                    if c.update:
                        defs_after_update_new = self.traverse(c.update, for_node, for_node, defs_after_body)
                    if self._are_defs_equal(defs_after_update_new, defs_after_update_prev):
                        break
                    defs_after_update_prev = defs_after_update_new
                new_defs = defs_at_header

            # Enhanced for (for (T v : iterable))
            elif isinstance(c, javalang.tree.EnhancedForControl):
                if c.iterable:
                    self.find_uses_in_expression(c.iterable, for_node, current_defs)

                defs_at_header = current_defs
                defs_after_body_prev = {}
                i = 0
                while i < MAX_LOOP_ITERATIONS:
                    i += 1
                    defs_for_this_iteration = self._merge_definitions(defs_at_header, defs_after_body_prev)

                    # Loop variable is defined at the header of each iteration
                    defs_with_loop_var = self._deepcopy_defs(defs_for_this_iteration)
                    
                    var_name = None
                    if hasattr(c, 'var') and hasattr(c.var, 'declarators') and c.var.declarators:
                        var_name = c.var.declarators[0].name
                    
                    if var_name:
                        defs_with_loop_var[var_name] = {for_node}
                        for_node.defs.add(var_name)
                    else:
                        print(f'Warning: Could not extract variable name from EnhancedForControl: {c.var}')

                    defs_after_body_new = defs_with_loop_var
                    if node.body:
                        defs_after_body_new = self.traverse(node.body, for_node, for_node, defs_with_loop_var)
                    if self._are_defs_equal(defs_after_body_new, defs_after_body_prev):
                        break
                    defs_after_body_prev = defs_after_body_new
                new_defs = defs_at_header
            else:
                # Unknown for type: keep traversal conservative
                print(f'Warning: Unknown for-loop control type: {type(c)}')
                if node.body:
                    self.traverse(node.body, for_node, for_node, current_defs)
                new_defs = current_defs

        # --- TRY/CATCH/FINALLY (conservative join handling) ---
        elif isinstance(node, javalang.tree.TryStatement):
            try_node = self._add_node(node)
            current_graph_node = try_node
            if control_node:
                self._add_control_dependency(control_node, try_node)

            # Main try block
            defs_after_try_block = self.traverse(node.block, try_node, try_node, current_defs)

            # Each catch gets its own control edge and local param def
            all_defs_after_catch_blocks = []
            for catch_clause in node.catches or []:
                catch_node = self._add_node(catch_clause)
                self._add_control_dependency(try_node, catch_node)
                defs_into_catch = self._deepcopy_defs(current_defs)
                param = catch_clause.parameter
                if param and param.name:
                    defs_into_catch[param.name] = {catch_node}
                    catch_node.defs.add(param.name)
                defs_after_catch = self.traverse(catch_clause.block, catch_node, catch_node, defs_into_catch)
                all_defs_after_catch_blocks.append(defs_after_catch)

            # Finally block is traversed for edges/effects but outcome is kept conservative
            defs_before_finally = current_defs
            if node.finally_block:
                self.traverse(
                    node.finally_block,
                    try_node,
                    try_node,  
                    defs_before_finally
                )

            new_defs = current_defs  # keep conservative

        # --- SYNCHRONIZED (treat like a block, add use for lock) ---
        elif hasattr(javalang.tree, 'SynchronizedStatement') and isinstance(node, javalang.tree.SynchronizedStatement):
            sync_node_content = f'synchronized ({self._get_node_content(node.lock)})'
            sync_node = self._add_node(node, content=sync_node_content)
            current_graph_node = sync_node
            
            if control_node:
                self._add_control_dependency(control_node, sync_node)

            self.find_uses_in_expression(node.lock, sync_node, current_defs)

            if node.block:
                new_defs = self.traverse(
                    node.block, 
                    sync_node,  
                    sync_node,
                    current_defs
                )
            else:
                new_defs = current_defs
        
        # --- SWITCH/CASE (treat cases as separate branches, then merge) ---
        elif isinstance(node, javalang.tree.SwitchStatement):
            switch_node = self._add_node(node)
            current_graph_node = switch_node
            if control_node:
                self._add_control_dependency(control_node, switch_node)

            # Use in switch selector expression
            self.find_uses_in_expression(node.expression, switch_node, current_defs)

            all_defs_after_cases = []
            if node.cases:
                for case_block in node.cases:
                    case_node = self._add_node(case_block)
                    self._add_control_dependency(switch_node, case_node)

                    defs_after_this_case_block = self.traverse(
                        case_block.statements,
                        case_node,
                        case_node,
                        current_defs
                    )
                    all_defs_after_cases.append(defs_after_this_case_block)

            # Also consider fall-through to "no case taken" path
            all_defs_after_cases.append(current_defs)
            new_defs = self._merge_definitions(*all_defs_after_cases)

        # --- Local variable declaration (defs + uses from initializers) ---
        elif isinstance(node, javalang.tree.LocalVariableDeclaration):
            line_node = self._add_node(node)
            current_graph_node = line_node
            if control_node:
                self._add_control_dependency(control_node, line_node)

            new_defs = self._deepcopy_defs(current_defs)
            for declarator in node.declarators:
                if declarator.initializer:
                    self.find_uses_in_expression(declarator.initializer, line_node, current_defs)
                var_name = declarator.name
                reaching_defs = current_defs.get(var_name, set())
                for def_node in reaching_defs:
                    self._add_data_dependency(line_node, def_node)
                new_defs[var_name] = {line_node}
                line_node.defs.add(var_name)

        # --- Assignment (uses on RHS; compound ops also use LHS as input) ---
        elif isinstance(node, javalang.tree.Assignment):
            assign_node = self._add_node(node)
            current_graph_node = assign_node
            if control_node:
                self._add_control_dependency(control_node, assign_node)

            # RHS uses
            self.find_uses_in_expression(node.value, assign_node, current_defs)

            # LHS variable names
            lhs_names = self._lhs_var_names(getattr(node, 'expressionl', None))

            # Compound assignments (+=, -=, ...) also read the LHS
            if getattr(node, 'type', '=') != '=':
                for nm in lhs_names:
                    self._register_use(nm, assign_node, current_defs)

            # Update reaching defs for all LHS names
            new_defs = self._deepcopy_defs(current_defs)
            for nm in lhs_names:
                reaching_defs = current_defs.get(nm, set())
                for def_node in reaching_defs:
                    self._add_data_dependency(assign_node, def_node)
                new_defs[nm] = {assign_node}
                assign_node.defs.add(nm)

        # --- Return ---
        elif isinstance(node, javalang.tree.ReturnStatement):
            return_node = self._add_node(node)
            current_graph_node = return_node
            if control_node:
                self._add_control_dependency(control_node, return_node)
            if node.expression:
                self.find_uses_in_expression(node.expression, return_node, current_defs)
            new_defs = current_defs

        # --- Break / Continue (control-only) ---
        elif isinstance(node, javalang.tree.BreakStatement):
            break_node = self._add_node(node)
            current_graph_node = break_node
            if control_node:
                self._add_control_dependency(control_node, break_node)
            new_defs = current_defs

        elif isinstance(node, javalang.tree.ContinueStatement):
            continue_node = self._add_node(node)
            current_graph_node = continue_node
            if control_node:
                self._add_control_dependency(control_node, continue_node)
            new_defs = current_defs

        # --- Block/StatementExpression/MethodInvocation and fall-through ---
        elif isinstance(node, javalang.tree.BlockStatement):
            new_defs = self.traverse(node.statements, parent_graph_node, control_node, current_defs)
            return new_defs

        elif isinstance(node, javalang.tree.StatementExpression):
            new_defs = self.traverse(node.expression, parent_graph_node, control_node, current_defs)
            return new_defs

        elif isinstance(node, javalang.tree.MethodInvocation):
            invocation_node = self._add_node(node)
            current_graph_node = invocation_node
            if control_node:
                self._add_control_dependency(control_node, invocation_node)
            # Account for qualifier + arguments as uses
            self.find_uses_in_expression(node, invocation_node, current_defs)
            new_defs = current_defs

        return new_defs

    def find_uses_in_expression(self, expr_node: Any, use_node: GraphNode, current_defs: DataFlowState):
        """Collect variable uses within an expression and connect them to currently reaching definitions."""
        if expr_node is None:
            return
        if isinstance(expr_node, str):
            self._register_use(expr_node, use_node, current_defs)
            return

        if isinstance(expr_node, javalang.tree.MemberReference):
            handled = False
            if expr_node.member:
                self._register_use(expr_node.member, use_node, current_defs)
                handled = True
            if isinstance(expr_node.qualifier, str):
                self._register_use(expr_node.qualifier, use_node, current_defs)
                handled = True
            elif expr_node.qualifier:
                self.find_uses_in_expression(expr_node.qualifier, use_node, current_defs)
                handled = True
            if not handled and hasattr(expr_node, 'name') and isinstance(expr_node.name, str):
                self._register_use(expr_node.name, use_node, current_defs)
            return

        # Literals/this: no variable uses
        if isinstance(expr_node, javalang.tree.Literal):
            return
        if isinstance(expr_node, javalang.tree.This):
            return

        # Super call: process arguments
        if isinstance(expr_node, javalang.tree.SuperMethodInvocation):
            for a in expr_node.arguments or []:
                self.find_uses_in_expression(a, use_node, current_defs)
            return

        # Method call: process qualifier and arguments
        if isinstance(expr_node, javalang.tree.MethodInvocation):
            if expr_node.qualifier:
                if isinstance(expr_node.qualifier, str):
                    self._register_use(expr_node.qualifier, use_node, current_defs)
                else:
                    self.find_uses_in_expression(expr_node.qualifier, use_node, current_defs)
            for arg in expr_node.arguments or []:
                self.find_uses_in_expression(arg, use_node, current_defs)
            return

        # Binary op: process both operands
        if isinstance(expr_node, javalang.tree.BinaryOperation):
            self.find_uses_in_expression(expr_node.operandl, use_node, current_defs)
            self.find_uses_in_expression(expr_node.operandr, use_node, current_defs)
            return

        # Unary op
        if hasattr(javalang.tree, 'UnaryOperation') and isinstance(expr_node, javalang.tree.UnaryOperation):
            if hasattr(expr_node, 'expression'):
                self.find_uses_in_expression(expr_node.expression, use_node, current_defs)
            elif hasattr(expr_node, 'operand'):
                self.find_uses_in_expression(expr_node.operand, use_node, current_defs)
            return

        # Ternary
        if hasattr(javalang.tree, 'TernaryExpression') and isinstance(expr_node, javalang.tree.TernaryExpression):
            self.find_uses_in_expression(expr_node.condition, use_node, current_defs)
            self.find_uses_in_expression(expr_node.if_true, use_node, current_defs)
            self.find_uses_in_expression(expr_node.if_false, use_node, current_defs)
            return

        # Cast
        if hasattr(javalang.tree, 'Cast') and isinstance(expr_node, javalang.tree.Cast):
            self.find_uses_in_expression(expr_node.expression, use_node, current_defs)
            return

        # Array index access
        if hasattr(javalang.tree, 'ArraySelector') and isinstance(expr_node, javalang.tree.ArraySelector):
            self.find_uses_in_expression(expr_node.primary, use_node, current_defs)
            self.find_uses_in_expression(expr_node.index, use_node, current_defs)
            return

        # Generic name-like node (e.g., SimpleName)
        if hasattr(expr_node, 'name') and isinstance(expr_node.name, str):
            self._register_use(expr_node.name, use_node, current_defs)
            if hasattr(expr_node, 'initializer'):
                self.find_uses_in_expression(expr_node.initializer, use_node, current_defs)
            return

        # Nested assignment inside an expression
        if isinstance(expr_node, javalang.tree.Assignment):
            self.find_uses_in_expression(expr_node.value, use_node, current_defs)
            lhs_names = self._lhs_var_names(getattr(expr_node, 'expressionl', None))
            if getattr(expr_node, 'type', '=') != '=':
                for nm in lhs_names:
                    self._register_use(nm, use_node, current_defs)
            return

        # Lists/tuples
        if isinstance(expr_node, (list, tuple)):
            for x in expr_node:
                self.find_uses_in_expression(x, use_node, current_defs)
            return

        # Fallback: try common attributes that may hold nested expressions
        for attr in ('expression', 'primary', 'qualifier', 'operand', 'inner', 'value'):
            if hasattr(expr_node, attr):
                self.find_uses_in_expression(getattr(expr_node, attr), use_node, current_defs)


def get_code_graph(full_method_lines: str, class_name: str = "DummyClass"):
    """Public entry: parse a Java method string and return a networkx.DiGraph labeled with code lines."""
    builder = CodeGraphBuilder()
    graph = builder.build(full_method_lines, class_name=class_name)
    if not graph:
        return None

    labels = {node_id: data['content'] for node_id, data in graph.nodes(data=True)}
    nx.set_node_attributes(graph, labels, 'label')
    return graph
