#!/usr/bin/env python3
"""stop-call-check: does every stop-like call in a Python robot repo reach a method that exists?

Static, standard library only. For each call `x.m()` where m looks like a stop (stop, damp, estop,
emergency, halt, brake, passive, zero_torque, disarm), it works out which class `x` was built from
(an assignment `x = Cls(...)` or `self.x = Cls(...)` with Cls defined in the same repo) and checks that
Cls, or one of its in-repo base classes, defines m. Verdicts:
  UNRESOLVED  the class is fully in the repo and defines no m: the call raises AttributeError at run time
  ok          the class (or an in-repo base) defines m, or sets self.m somewhere
  unknown     the class has a base outside the repo or a __getattr__, so m may come from elsewhere
  untyped     the receiver's class could not be worked out (not reported unless --all)
Exit code 1 when any UNRESOLVED call is found. It reads code and runs none of it.
"""
import ast
import os
import re
import sys

STOP_RE = re.compile(r"(?i)(stop|damp|e_?stop|emergency|halt|brake|passive|zero_?torque|disarm)")
SKIP_DIRS = {".git", "node_modules", "venv", ".venv", "build", "dist", "__pycache__"}


def py_files(root):
    for d, dirs, files in os.walk(root):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
        for f in sorted(files):
            if f.endswith(".py"):
                yield os.path.join(d, f)


def base_name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def modname(path):
    m = path[:-3].replace(os.sep, ".")
    return m[:-9] if m.endswith(".__init__") else m


def collect_classes(trees):
    """qualified name 'pkg.mod.Cls' -> dict(methods, self_attrs, bases, getattr, where, file)."""
    classes = {}
    for path, tree in trees:
        mod = modname(path)
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            methods, self_attrs = set(), set()
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    methods.add(item.name)
                elif isinstance(item, ast.Assign):
                    for t in item.targets:
                        if isinstance(t, ast.Name):
                            methods.add(t.id)
            for sub in ast.walk(node):
                if isinstance(sub, ast.Attribute) and isinstance(sub.ctx, ast.Store) \
                        and isinstance(sub.value, ast.Name) and sub.value.id == "self":
                    self_attrs.add(sub.attr)
            q = mod + "." + node.name
            classes[q] = {"methods": methods, "self_attrs": self_attrs,
                          "bases": [base_name(b) for b in node.bases],
                          "getattr": "__getattr__" in methods or "__getattribute__" in methods,
                          "where": "{}:{}".format(path, node.lineno), "file": path,
                          "dup": q in classes}
    return classes


def module_suffixes(paths):
    """Every dotted tail of every module in the repo ('a.b.c' -> 'a.b.c', 'b.c', 'c'; and packages)."""
    out = set()
    for p in paths:
        parts = modname(p).split(".")
        for i in range(len(parts)):
            for j in range(i + 1, len(parts) + 1):
                out.add(".".join(parts[i:j]))
    return out


def file_scope(path, tree, classes, repo_mods=frozenset()):
    """Names visible in one file -> qualified class: its own classes, then from-imports of repo modules,
    then any class name defined exactly once in the repo. A name imported from a module outside the
    repo shadows a same-named repo class."""
    by_name = {}
    for q in classes:
        by_name.setdefault(q.rsplit(".", 1)[1], []).append(q)
    scope = {n: qs[0] for n, qs in by_name.items() if len(qs) == 1}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            M = node.module or ""
            in_repo = node.level > 0 or M in repo_mods
            for a in node.names:
                cands = [q for q in by_name.get(a.name, []) if M and (
                    q.rsplit(".", 1)[0] == M or q.rsplit(".", 1)[0].endswith("." + M)
                    or q.rsplit(".", 1)[0].startswith(M + ".") or ("." + M + ".") in q.rsplit(".", 1)[0])]
                if len(cands) == 1:
                    scope[a.asname or a.name] = cands[0]
                elif not in_repo:  # the library's class, not a same-named one of ours
                    scope.pop(a.asname or a.name, None)
        elif isinstance(node, ast.Import):
            for a in node.names:
                if a.asname and a.name not in repo_mods:
                    scope.pop(a.asname, None)
    mod = modname(path)
    for q in classes:
        if q.rsplit(".", 1)[0] == mod:
            scope[q.rsplit(".", 1)[1]] = q
    return scope


def resolve(cls, classes, attr, scopes, seen=None):
    """'ok', 'unknown' or 'UNRESOLVED' for attr on in-repo class cls."""
    seen = seen or set()
    if cls in seen:
        return "unknown"
    seen.add(cls)
    c = classes[cls]
    if c["dup"]:
        return "unknown"
    if attr in c["methods"] or attr in c["self_attrs"]:
        return "ok"
    if c["getattr"]:
        return "unknown"
    verdict = "UNRESOLVED"
    for b in c["bases"]:
        if b is None:
            return "unknown"
        if b == "object":
            continue
        bq = scopes[c["file"]].get(b)
        if bq is None:
            return "unknown"
        r = resolve(bq, classes, attr, scopes, seen)
        if r == "ok":
            return "ok"
        if r == "unknown":
            verdict = "unknown"
    return verdict


def is_none(v):
    return isinstance(v, ast.Constant) and v.value is None


def ctor_class(value, scope):
    if isinstance(value, ast.Call):
        return scope.get(base_name(value.func))
    return None


def scan(root, show_all=False):
    trees = []
    for p in py_files(root):
        try:
            with open(p, "rb") as fh:
                trees.append((os.path.relpath(p, root), ast.parse(fh.read(), filename=p)))
        except (SyntaxError, ValueError):
            continue
    classes = collect_classes(trees)
    repo_mods = module_suffixes([p for p, _ in trees])
    scopes = {path: file_scope(path, tree, classes, repo_mods) for path, tree in trees}
    rows = []
    for path, tree in trees:
        scope = scopes[path]
        # var -> class, per function (module level = the tree). A name assigned two different
        # classes, or anything we cannot type, or a parameter, is untyped in that function.
        names = {}      # id(scope node) -> {var: class or None}
        parent = {}     # id(function node) -> enclosing scope node
        FUNCS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)

        def note(table, var, c):
            if var in table and table[var] != c:
                table[var] = None
            else:
                table[var] = c

        def walk_scope(node, scope_node):
            table = names.setdefault(id(scope_node), {})
            for child in ast.iter_child_nodes(node):
                if isinstance(child, FUNCS):
                    # methods do not see their class body: skip a ClassDef scope
                    parent[id(child)] = parent.get(id(scope_node)) if isinstance(scope_node, ast.ClassDef) else scope_node
                    inner = names.setdefault(id(child), {})
                    a = child.args
                    for arg in a.posonlyargs + a.args + a.kwonlyargs + [a.vararg, a.kwarg]:
                        if arg is not None:
                            inner[arg.arg] = None
                    walk_scope(child, child)
                    continue
                if isinstance(child, ast.ClassDef):
                    parent[id(child)] = scope_node
                    walk_scope(child, child)
                    continue
                if isinstance(child, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.NamedExpr)):
                    targets = child.targets if isinstance(child, ast.Assign) else [child.target]
                    v = getattr(child, "value", None)
                    if is_none(v) and not isinstance(child, ast.AugAssign):
                        walk_scope(child, scope_node)
                        continue  # `x = None` before `x = Cls()` says nothing about x's class
                    c = ctor_class(v, scope) if v is not None and not isinstance(child, ast.AugAssign) else None
                    for t in targets:
                        for n in ast.walk(t):
                            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                                note(table, n.id, c if t is n else None)
                elif isinstance(child, (ast.For, ast.AsyncFor, ast.comprehension)):
                    for n in ast.walk(child.target):
                        if isinstance(n, ast.Name):
                            note(table, n.id, None)
                elif isinstance(child, ast.withitem) and child.optional_vars is not None:
                    for n in ast.walk(child.optional_vars):
                        if isinstance(n, ast.Name):
                            note(table, n.id, None)
                elif isinstance(child, ast.ExceptHandler) and child.name:
                    note(table, child.name, None)
                walk_scope(child, scope_node)

        walk_scope(tree, tree)

        def lookup(var, scope_node):
            while scope_node is not None:
                table = names.get(id(scope_node), {})
                if var in table:
                    return table[var]
                scope_node = parent.get(id(scope_node))
            return None

        self_map = {}   # id(class node) -> {attr: class or None}
        for cnode in [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]:
            m = {}
            for sub in ast.walk(cnode):
                if isinstance(sub, (ast.Assign, ast.AnnAssign)):
                    targets = sub.targets if isinstance(sub, ast.Assign) else [sub.target]
                    if sub.value is None or is_none(sub.value):
                        continue
                    c = ctor_class(sub.value, scope)
                    for t in targets:
                        if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == "self":
                            note(m, t.attr, c)
            self_map[id(cnode)] = m

        def visit(node, owner, fscope):
            for child in ast.iter_child_nodes(node):
                nxt = child if isinstance(child, ast.ClassDef) else owner
                nfs = child if isinstance(child, FUNCS) else fscope
                if isinstance(child, ast.Call) and isinstance(child.func, ast.Attribute) \
                        and STOP_RE.search(child.func.attr):
                    recv, attr, cls = child.func.value, child.func.attr, None
                    if isinstance(recv, ast.Name):
                        cls = lookup(recv.id, fscope)
                        label = recv.id
                    elif isinstance(recv, ast.Attribute) and isinstance(recv.value, ast.Name) and recv.value.id == "self":
                        cls = self_map.get(id(owner), {}).get(recv.attr) if owner is not None else None
                        label = "self." + recv.attr
                    else:
                        label = ast.unparse(recv) if hasattr(ast, "unparse") else "?"
                    verdict = resolve(cls, classes, attr, scopes) if cls else "untyped"
                    rows.append((verdict, path, child.lineno, label, attr, cls,
                                 classes[cls]["where"] if cls else ""))
                visit(child, nxt, nfs)
        visit(tree, None, tree)
    return rows, len(trees)


def main(argv):
    show_all = "--all" in argv
    roots = [a for a in argv[1:] if not a.startswith("--")] or ["."]
    bad = 0
    total = {}
    for root in roots:
        rows, n = scan(root, show_all)
        counts = {}
        for r in rows:
            counts[r[0]] = counts.get(r[0], 0) + 1
        print("== {}: {} Python files, {} stop-like calls: {}".format(
            root, n, len(rows), ", ".join("{} {}".format(k, v) for k, v in sorted(counts.items())) or "none"))
        for verdict, path, line, label, attr, cls, where in sorted(rows, key=lambda r: (r[0] != "UNRESOLVED", r[1], r[2])):
            if verdict == "UNRESOLVED" or (show_all and verdict != "untyped") or show_all == "untyped":
                print("  {:<10} {}:{}  {}.{}()  -> class {} ({})".format(verdict, path, line, label, attr, cls, where))
        bad += counts.get("UNRESOLVED", 0)
        for k, v in counts.items():
            total[k] = total.get(k, 0) + v
        total["files"] = total.get("files", 0) + n
    if len(roots) > 1:
        print("== total: {} Python files, {} stop-like calls: {}".format(
            total.pop("files", 0), sum(total.values()), ", ".join("{} {}".format(k, v) for k, v in sorted(total.items()))))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
