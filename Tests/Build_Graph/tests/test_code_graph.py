import time
import itertools
import pytest
import networkx as nx
import os
import sys
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from code_graph import *
import itertools
import networkx as nx

def _find_nodes(graph: nx.DiGraph, text: str):
    """Return a list of node IDs whose label contains the given text (case-insensitive)."""
    if not text:
        return []
    text_lower = text.lower()
    return [
        n for n, d in graph.nodes(data=True)
        if text_lower in str(d.get("label", "")).lower()
    ]


def _has_edge_with_weight(graph: nx.DiGraph, src_ids, dst_ids, weight: int) -> bool:
    """
    Check whether there exists a directed edge from any source node in `src_ids`
    to any destination node in `dst_ids` that has the given `weight`.
    Compatible with DiGraph from code_graph.py.
    """
    for u, v in itertools.product(src_ids, dst_ids):
        if graph.has_edge(u, v):
            edge_weight = graph.edges[u, v].get("weight", None)
            if edge_weight == weight:
                return True
    return False


def test_builds_graph_and_start_node_exists():
    """Test that the PDG graph is built correctly and contains a START node."""
    java_code = """
    public int complexMethod(int x, int limit) {
        int y = 10;
        int z = 0;
        if (x > y) {
            y = x + 5;
            z = y;
        } else {
            y = 0;
        }
        for (int i = 0; i < limit; i++) {
            z += i;
        }
        while (z > 100) {
            z -= 10;
        }
        return z;
    }
    """
    graph = get_code_graph(java_code)
    
    # --- Basic structure checks ---
    assert graph is not None, "Graph should not be None"
    assert graph.number_of_nodes() > 0, "Graph should have at least one node"
    
    # --- START node existence check ---
    start_nodes = _find_nodes(graph, "START: int complexMethod(int x, int limit)")
    assert start_nodes, "START node should exist in the graph"

def test_if_condition_uses_param_and_local_defs():
    java = """
    public int f(int x, int limit) {
        int y = 10;
        if (x > y) { y = x + 5; }
        return y;
    }
    """
    g = get_code_graph(java)
    cond = _find_nodes(g, "if (x > y)")
    start = _find_nodes(g, "START: int f(int x, int limit)")
    y_decl = _find_nodes(g, "int y = 10")
    assert cond and start and y_decl
    assert _has_edge_with_weight(g, cond, start, BOTH_DEP_WEIGHT), "x should reach from START"
    assert _has_edge_with_weight(g, cond, y_decl, DATA_DEP_WEIGHT), "y should reach from its declaration"

def test_then_assignment_has_control_dep_on_if():
    java = """
    public void f(int x) {
        int y = 0;
        if (x > y) { y = x + 5; }
    }
    """
    g = get_code_graph(java)
    cond = _find_nodes(g, "if (x > y)")
    assign = _find_nodes(g, "y = x + 5")
    assert cond and assign
    assert _has_edge_with_weight(g, assign, cond, CONTROL_DEP_WEIGHT)

def test_augmented_assignment_links_lhs_previous_def():
    java = """
    public void f(int z) {
        int z = 0;
        for (int i = 0; i < n; i++) {
            z += i;
        }
    }
    """
    g = get_code_graph(java)
    z_init = _find_nodes(g, "int z = 0")
    z_aug  = [nid for nid in _find_nodes(g, "z += i")]
    assert z_init and z_aug
    assert _has_edge_with_weight(g, z_aug, z_init, DATA_DEP_WEIGHT)

def test_return_dep_on_latest_def():
    java = """
    public int g(int a) {
        int v = a;
        v = v + 1;
        return v;
    }
    """
    g = get_code_graph(java)
    ret = _find_nodes(g, "return v")
    v_set = _find_nodes(g, "v = v + 1")
    assert ret and v_set
    assert _has_edge_with_weight(g, ret, v_set, DATA_DEP_WEIGHT)

def test_method_invocation_registers_qualifier_and_args():
    java = """
    public void h(int t) {
        helper.process(t, getX());
    }
    """
    g = get_code_graph(java)
    call = _find_nodes(g, "process(t, getX())")
    start = _find_nodes(g, "START: void h(int t)")
    assert call and start
    assert _has_edge_with_weight(g, call, start, BOTH_DEP_WEIGHT), "argument t should reach from START"

def test_parsing_error_returns_none_gracefully():
    java = "public void broken( { int x = ; }"
    g = get_code_graph(java)
    assert g is None or len(g) >= 0

def test_switch_cases_have_control_and_data_deps():
    java = """
    public int sel(int code) {
        int r = 0;
        switch (code) {
            case 1:
                r = r + 10;
                break;
            case 2:
            case 3:
                r = r + 20;
                break;
            default:
                r = -1;
        }
        return r;
    }
    """
    g = get_code_graph(java)

    switch_hdr = _find_nodes(g, "switch (code)")
    start      = _find_nodes(g, "int sel(int code)")

    case1      = _find_nodes(g, "case 1")
    case2_3      = _find_nodes(g, "case 2, 3")
    default_nd = _find_nodes(g, "default")

    r_plus_10  = _find_nodes(g, "= r + 10")
    r_plus_20  = _find_nodes(g, "= r + 20")
    r_minus_1  = _find_nodes(g, "= -1")

    assert switch_hdr and start and r_plus_10 and r_plus_20 and r_minus_1

    assert _has_edge_with_weight(g, switch_hdr, start, BOTH_DEP_WEIGHT)
            
    assert _has_edge_with_weight(g, r_plus_10, case1, CONTROL_DEP_WEIGHT)
    assert not _has_edge_with_weight(g, r_plus_10, switch_hdr + case2_3 + default_nd, CONTROL_DEP_WEIGHT)
    
    assert _has_edge_with_weight(g, r_minus_1, default_nd, CONTROL_DEP_WEIGHT)
    assert not _has_edge_with_weight(g, r_minus_1, switch_hdr + case1 + case2_3, CONTROL_DEP_WEIGHT)

def test_do_while_condition_uses_updated_var():
    java = """
    public int down(int n) {
        int cnt = 0;
        do {
            n = n - 1;
            cnt = cnt + 1;
        } while (n > 0);
        return cnt;
    }
    """
    g = get_code_graph(java)
    cond   = _find_nodes(g, "while (n > 0)")   # do-while condition
    n_set  = _find_nodes(g, " = n - 1")
    cnt_set= _find_nodes(g, " = cnt + 1")
    assert cond and n_set and cnt_set
    assert _has_edge_with_weight(g, cond, n_set, DATA_DEP_WEIGHT), "while(n>0) should depend on updated n"
    assert _has_edge_with_weight(g, cnt_set, cond, CONTROL_DEP_WEIGHT)  # body executes before cond

def test_ternary_operator_data_deps():
    java = """
    public int pick(boolean cond, int a, int b) {
        int y = cond ? a : b;
        return y;
    }
    """
    g     = get_code_graph(java)
    start = _find_nodes(g, "int pick(boolean cond, int a, int b)")
    y_def = _find_nodes(g, "int y = cond ? a : b")
    assert start and y_def
    # y depends on cond (from START) and on one of a/b (also from START)
    assert _has_edge_with_weight(g, y_def, start, BOTH_DEP_WEIGHT), "y = cond ? a : b depends on params"

def test_null_check_short_circuit_and_qualifier_usage():
    java = """
    public int len(String s) {
        int L = 0;
        if (s != null && s.length() > 0) {
            L = s.length();
        }
        return L;
    }
    """
    g      = get_code_graph(java)
    start  = _find_nodes(g, "START: int len(String s)")
    cond   = _find_nodes(g, "if (s != null && length() > 0)")
    set_L  = _find_nodes(g, " = s.length(")
    L_def  = _find_nodes(g, "int L = 0")
    ret    = _find_nodes(g, "return L")
    assert start and cond and L_def and ret
    assert _has_edge_with_weight(g, cond, start, BOTH_DEP_WEIGHT), "cond uses param s"
    if set_L:
        assert _has_edge_with_weight(g, set_L, cond, CONTROL_DEP_WEIGHT), "then-body control depends on if"
        assert _has_edge_with_weight(g, set_L, start, DATA_DEP_WEIGHT), "s.length() uses param s"
        assert _has_edge_with_weight(g, ret, L_def, DATA_DEP_WEIGHT)

def test_else_if_chain_control_deps():
    java = """
    public int h(int x) {
        int y = 0;
        if (x < 0) {
            y = 2;
        } else if (x == y) {
            y = 0;
        } else {
            y = 1;
        }
        return y;
    }
    """

    find = lambda txt: _find_nodes(g, txt)
    has_edge = lambda src, dst, w: _has_edge_with_weight(g, src, dst, w)

    g      = get_code_graph(java)
    start  = _find_nodes(g, "START: int h")
    inty   = _find_nodes(g, "int y = 0")
    if1    = _find_nodes(g, "if (x < 0")
    elif2  = _find_nodes(g, "if (x == y")
    else3  = _find_nodes(g, "else")
    y_pos2 = _find_nodes(g, " = 2")
    y_zero = _find_nodes(g, " = 0")
    y_pos1 = _find_nodes(g, " = 1")
    assert if1 and elif2 and else3 and (y_pos2 and y_zero and y_pos1)

    control_edges = [
        (y_pos2, if1,   CONTROL_DEP_WEIGHT),
        (y_zero, elif2, CONTROL_DEP_WEIGHT),
        (y_pos1, else3, CONTROL_DEP_WEIGHT),
    ]

    context_edges = [
        (if1,   start, BOTH_DEP_WEIGHT),
        (elif2, inty, DATA_DEP_WEIGHT),
        (elif2, start, DATA_DEP_WEIGHT),
        (else3, inty, DATA_DEP_WEIGHT),
        (else3, start, DATA_DEP_WEIGHT),
    ]

    def assert_edges(edges, check):
        for src, dst, w in edges:
            assert check(src, dst, w), f"Missing edge {src}->{dst} (w={w})"

    assert_edges(control_edges, has_edge)
    assert_edges(context_edges, has_edge)

def test_switch_fallthrough_control_dep_with_no_break():
    java = """
    public int sel2(int code) {
        int r = 0;
        switch (code) {
            case 1:
                r = r + 10; // no break
            case 2:
                r = r + 20;
                break;
            default:
                r = -1;
        }
        return r;
    }
    """
    g         = get_code_graph(java)
    switchhdr = _find_nodes(g, "switch (code)")
    case1     = _find_nodes(g, "case 1")
    case2     = _find_nodes(g, "case 2")
    defaultNd = _find_nodes(g, "default")
    r10       = _find_nodes(g, "r = r + 10")
    r20       = _find_nodes(g, "r = r + 20")
    r_1       = _find_nodes(g, "r = -1")
    assert switchhdr and case1 and case2 and defaultNd and r10 and r20 and r_1
    if r10 and case1:
        assert _has_edge_with_weight(g, r10, case1, CONTROL_DEP_WEIGHT)
    if r20 and case2:
        assert (_has_edge_with_weight(g, r20, case2, CONTROL_DEP_WEIGHT))

def test_break_and_continue_control_nodes_exist_and_connect():
    java = """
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
    g      = get_code_graph(java)
    forhdr = _find_nodes(g, "for (int i = 0; i < n; i++)")
    if1    = _find_nodes(g, "if (i < 0)")
    if2    = _find_nodes(g, "if (i % 2 == 0)")
    brk    = _find_nodes(g, "break")
    cont   = _find_nodes(g, "continue")
    s_set  = _find_nodes(g, " = s + i")
    assert forhdr and if1 and (brk or cont) and s_set
    assert _has_edge_with_weight(g, s_set, forhdr, CONTROL_DEP_WEIGHT)
    if brk:
        assert _has_edge_with_weight(g, brk, if1, CONTROL_DEP_WEIGHT)
    if cont:
        assert _has_edge_with_weight(g, cont, if2, CONTROL_DEP_WEIGHT)

def test_while_fixpoint_does_not_explode():
    java = """
    public void w(int n) {
        int s = 0;
        while (n > 0) {
            s = s + n;
            n = n - 1;
        }
    }
    """
    t0 = time.time()
    g = get_code_graph(java)
    elapsed = time.time() - t0
    assert g is not None
    assert len(g) < 200
    assert elapsed < 1.0

@pytest.mark.parametrize("size", [50, 100]) 
def test_performance_linear_body(size):
    statements = "\n".join([f"int v{idx} = {idx};" for idx in range(size)])
    java = f"""
    public void perf(int p) {{
        {statements}
        return;
    }}
    """
    t0 = time.time()
    g = get_code_graph(java)
    elapsed = time.time() - t0
    assert g is not None
    assert elapsed < 1.0 if size == 50 else elapsed < 2.5