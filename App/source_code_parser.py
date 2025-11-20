import re
import os


def get_file_path(class_name, project_path):
    """Finds the .java file for a given class name."""
    file_path = None
    for root, _, files in os.walk(project_path):
        if f"{class_name}.java" in files:
            file_path = os.path.join(root, f"{class_name}.java")
            break
    return file_path

def count_loc(full_class_name, method_name, project_path):
    """
    Count the number of code lines (LOC) inside a Java method/constructor.
    """
    class_name = full_class_name.split('.')[-1].split('$')[-1]
    file_path = get_file_path(class_name, project_path)
    if file_path is None:
        return None

    try:
        source = open(file_path, 'r', encoding='utf-8', errors='ignore').read()
    except Exception:
        source = open(file_path, 'r', errors='ignore').read()

    def _remove_generics(s: str) -> str:
        out = []
        depth = 0
        for ch in s:
            if ch == '<':
                depth += 1
            elif ch == '>':
            	if depth > 0:
                    depth -= 1
            elif depth == 0:
                out.append(ch)
        return ''.join(out)

    def _normalize_type(t: str) -> str:
        t = _remove_generics(t)
        t = t.strip()
        t = re.split(r'[.$]', t)[-1]
        return t

    def _parse_signature(signature_str):
        # Parses "methodName(pkg.Type1,Type2)" into ("methodName", ["Type1", "Type2"])
        match = re.match(r'(.+?)\s*\((.*)\)', signature_str)
        if not match:
            return signature_str, []
        
        name, params_raw = match.groups()
        if not params_raw:
            return name, []
            
        params = params_raw.split(',')
        normalized_params = [_normalize_type(p) for p in params]

        return name, normalized_params

    # --- map JVM constructor token to Java source name ---
    is_ctor = method_name.startswith('<init>')
    parsed_name, target_params = _parse_signature(method_name)
    target_name = class_name if is_ctor else parsed_name
    # -----------------------------------------------------

    # Remove block comments but keep line numbers by replacing with newlines
    def strip_block_comments(text: str) -> str:
        out = []
        i = 0
        n = len(text)
        in_block = False
        in_line_comment = False
        while i < n:

            if in_line_comment and text[i] == '\n':
                in_line_comment = False

            if not in_block and not in_line_comment and i + 1 < n and text[i] == '/' and text[i+1] == '/':
                in_line_comment = True

            if not in_block and not in_line_comment and i + 1 < n and text[i] == '/' and text[i+1] == '*':
                in_block = True
                out.append(' ')
                i += 2
                continue
            if in_block and i+1 < n and text[i] == '*' and text[i+1] == '/':
                in_block = False
                out.append(' ')
                i += 2
                continue
            if not in_block:
                out.append(text[i])
            else:
                if text[i] == '\n':
                    out.append('\n')
            i += 1
        return ''.join(out)

    source = strip_block_comments(source)
    source_lines = source.splitlines(keepends=True)

    def strip_line_comment(line: str) -> str:
        in_s = False
        in_d = False
        i = 0
        while i < len(line):
            ch = line[i]
            if ch == '\\':
                i += 2
                continue
            if ch == "'" and not in_d:
                in_s = not in_s
            elif ch == '"' and not in_s:
                in_d = not in_d
            elif ch == '/' and not in_s and not in_d:
                if i+1 < len(line) and line[i+1] == '/':
                    return line[:i]
            i += 1
        return line

    method_start_pat = re.compile(
        r'^\s*'
        r'(?:@\w+(?:\([^)]*\))?\s*)*'
        r'(?:public|private|protected)?\s*'
        r'(?:static\s+|final\s+|synchronized\s+|native\s+|abstract\s+)*\s*'
        r'(?:<[^>]+>\s*)?'
        r'(?:[\w$\[\].<>?,]+\s+)?'
        + re.escape(target_name) +
        r'\s*\('
    )

    def count_parens(line: str) -> int:
        in_s = in_d = False
        bal = 0
        i = 0
        while i < len(line):
            ch = line[i]
            if ch == '\\':
                i += 2
                continue
            if ch == "'" and not in_d:
                in_s = not in_s
            elif ch == '"' and not in_s:
                in_d = not in_d
            elif not in_s and not in_d:
                if ch == '(':
                    bal += 1
                elif ch == ')':
                    bal -= 1
            i += 1
        return bal

    def count_braces(line: str):
        in_s = in_d = False
        o = c = 0
        i = 0
        while i < len(line):
            ch = line[i]
            if ch == '\\':
                i += 2
                continue
            if ch == "'" and not in_d:
                in_s = not in_s
            elif ch == '"' and not in_s:
                in_d = not in_d
            elif not in_s and not in_d:
                if ch == '{': o += 1
                elif ch == '}': c += 1
            i += 1
        return o, c

    method_found = False
    header_done = False
    header_buffer = "" # Added to collect header for signature check
    paren_bal = 0
    brace_depth = 0
    line_counter = 0
    full_method_lines = []

    for raw in source_lines:
        line = strip_line_comment(raw)

        if not method_found:
            if method_start_pat.search(line):
                method_found = True
                header_done = False
                header_buffer = line # Start collecting header
                paren_bal = 0
                brace_depth = 0
                line_counter = 0
                full_method_lines = [line.rstrip() + '\n']

        if method_found and not header_done:
            # Append to buffer only if it's not the first line
            if header_buffer is not line:
                header_buffer += line
                full_method_lines.append(line.rstrip() + '\n')
            
            paren_bal += count_parens(line)
            
            # When header parameters are finished, check signature
            if paren_bal <= 0:
                is_match = False
                param_match = re.search(r'\((.*)\)', header_buffer, re.DOTALL)
                if param_match:
                    found_params = []
                    params_str = param_match.group(1).strip()
                    if params_str:
                        for part in params_str.split(','):
                            part = _remove_generics(part)
                            tokens = part.strip().split()
                            if len(tokens) >= 2:
                                param_type = _normalize_type(tokens[-2])
                                found_params.append(param_type)
                    if found_params == target_params:
                        is_match = True
                
                if not is_match:
                    # Not the correct signature, reset and continue searching
                    method_found = False
                    full_method_lines = []
                    continue

                # Signature matches, proceed with original logic
                if ';' in line and '{' not in line: # Abstract method
                    method_found = False
                    continue

            opens, closes = count_braces(line)
            if opens > 0:
                header_done = True
                brace_depth += (opens - closes)
                if line.strip():
                    line_counter += 1
                
                if brace_depth <= 0:
                    return {
                        'loc': line_counter,
                        'full_method_lines': ''.join(full_method_lines)
                    }
                continue

        elif method_found and header_done:
            opens, closes = count_braces(line)
            brace_depth += opens
            brace_depth -= closes
            full_method_lines.append(line.rstrip() + '\n')

            if line.strip():
                line_counter += 1

            if brace_depth <= 0:
                # Found the specific method and counted its LOC
                return {
                    'loc': line_counter,
                    'full_method_lines': ''.join(full_method_lines)
                }
                # return line_counter
    
    return None # Return None if the specific method was not found
