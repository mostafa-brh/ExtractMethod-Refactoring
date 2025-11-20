import os
import javalang

# global cache for class -> methods
_CLASS_INDEX = None

def build_class_index(source_dir):
    """
    Scan all .java files once and build a dictionary:
      class_name -> set(methods)
    """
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

def ensure_index(project_path):
    """Make sure the global index is built only once."""
    global _CLASS_INDEX
    if _CLASS_INDEX is None:
        _CLASS_INDEX = build_class_index(project_path)
    return _CLASS_INDEX

def method_exists_in_class(source_dir, target_class, target_method):
    """
    Lookup class and method in the pre-built index.
    """
    index = ensure_index(source_dir)
    methods = index.get(target_class)
    if not methods:
        return False
    return target_method in methods
