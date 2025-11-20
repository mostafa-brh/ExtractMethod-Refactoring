# long_methods_validation.py

import os
import javalang

# cache per-project: source_dir -> class_index
_CLASS_INDEXES = {}

def build_class_index(source_dir):
    class_index = {}
    for root, _, files in os.walk(source_dir):
        for file in files:
            if not file.endswith('.java'):
                continue
            file_path = os.path.join(root, file)
            try:
                with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()
                tree = javalang.parse.parse(content)

                for _, class_node in tree.filter(javalang.tree.TypeDeclaration):
                    cname = class_node.name
                    methods = {m.name for m in getattr(class_node, 'methods', [])}
                    constructors = {c.name for c in getattr(class_node, 'constructors', [])}
                    all_methods = methods.union(constructors)

                    if cname in class_index:
                        class_index[cname].update(all_methods)
                    else:
                        class_index[cname] = all_methods
            except Exception:
                continue
    return class_index

def ensure_index(source_dir):
    """Make sure each project's index is built once (per source_dir)."""
    if source_dir not in _CLASS_INDEXES:
        _CLASS_INDEXES[source_dir] = build_class_index(source_dir)
    return _CLASS_INDEXES[source_dir]

def method_exists_in_class(source_dir, target_class, target_method):
    index = ensure_index(source_dir)
    methods = index.get(target_class)
    if not methods:
        return False
    return target_method in methods

def reset_index(source_dir=None):
    """Optional: reset one project or all (for manual invalidation)."""
    if source_dir is None:
        _CLASS_INDEXES.clear()
    else:
        _CLASS_INDEXES.pop(source_dir, None)
