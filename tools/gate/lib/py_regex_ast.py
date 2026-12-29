#!/usr/bin/env python3
"""AST-based regex extractor for Python files (Gate Rule G2)."""
import ast, json, re, sys, warnings
warnings.filterwarnings('ignore', category=SyntaxWarning)

def check_file(path):
    findings = []
    try:
        src = open(path, "r", encoding="utf-8", errors="replace").read()
        tree = ast.parse(src, filename=path)
    except SyntaxError as e:
        return []

    lines = src.splitlines()

    def get_func_context(node_stack):
        names = []
        for n in node_stack:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                names.append(n.name)
        return " ".join(names)

    stack = []
    def visit(node):
        stack.append(node)
        if isinstance(node, ast.Call):
            fn = node.func
            is_re = False
            if isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name) and fn.value.id == "re":
                if fn.attr in ("compile", "match", "search", "findall", "finditer", "sub", "fullmatch", "split"):
                    is_re = True
            if is_re and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                arg = node.args[0]
                pattern = arg.value
                lineno = arg.lineno
                raw_line = lines[lineno - 1] if 0 < lineno <= len(lines) else ""
                # Check raw string prefix in source slice
                raw_src = ast.get_source_segment(src, arg) or ""
                is_raw = bool(re.match(r'^[rRbBuUfF]*[rR]', raw_src))
                # G2a: compile
                try:
                    re.compile(pattern)
                except re.error as err:
                    findings.append({
                        "sub": "G2a", "severity": "fail", "line": lineno,
                        "msg": f"Invalid Python regex: {err}"
                    })
                # G2b: non-raw string with \d, \b, \s, \w
                if not is_raw and re.search(r'\\[dbswDBSW]', raw_src):
                    findings.append({
                        "sub": "G2b", "severity": "warn", "line": lineno,
                        "msg": "Python regex built from non-raw string containing backslash escape (use r'...' raw string)"
                    })
                # G2c: literal-letter class heuristic
                if re.match(r'^\^?-?(?:\[?[dws]\]?[*+?]?|\([^)]*\)|\.?)+\$?$', pattern) and re.search(r'[dws]', pattern) and not re.search(r'\\[dws]', pattern):
                    if re.match(r'^\^?-?(?:\[?[dws]\]?[*+?]?|\(\.\[?[dws]\]?[*+?]?\)\??|\.?)+\$?$', pattern):
                        ctx = raw_line + " " + get_func_context(stack)
                        numeric = bool(re.search(r'intEnv|parseInt|Number\(|_MAX|_MIN|PORT|TIMEOUT|COUNT|LIMIT|digits', ctx))
                        findings.append({
                            "sub": "G2c", "severity": "fail" if numeric else "warn", "line": lineno,
                            "msg": f"Suspicious literal-letter regex pattern {pattern!r} (missing backslash before d/w/s?)"
                        })
        for child in ast.iter_child_nodes(node):
            visit(child)
        stack.pop()

    visit(tree)
    return findings

if __name__ == "__main__":
    out = {}
    for p in sys.argv[1:]:
        res = check_file(p)
        if res:
            out[p] = res
    print(json.dumps(out))
