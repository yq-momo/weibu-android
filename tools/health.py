"""Small read-only checks for runtime imports, regression routes, and docs."""
import ast
from itertools import combinations
import re
from pathlib import Path, PurePosixPath
import sys
import tomllib
from urllib.parse import unquote, urlsplit


RUNTIME_DOCS = ("AGENTS.md", "README.md", "design/INDEX.md", "design/DEV_PREVIEW.md",
                "design/QUALITY.md", "design/PRODUCT_ACCEPTANCE.md")
LINK = re.compile(r"(?<!!)\[[^\]\n]+\]\(([^)\s]+)")
SCRIPT = re.compile(r"`?((?:tests/)?[A-Za-z0-9_./-]+\.py)`?")
FORBIDDEN = {"tests", "tools", "preview"}
ALIASES = {"PIL": "pillow", "yaml": "pyyaml", "cv2": "opencv-python",
           "bs4": "beautifulsoup4", "sklearn": "scikit-learn"}


def _tree(path):
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def _imports(tree):
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = "." * node.level + (node.module or "")
            if base:
                found.add(base)
            if node.level and not node.module:
                found.update("." * node.level + alias.name for alias in node.names if alias.name != "*")
            elif node.module == "modules" and not node.level:
                found.update("modules." + alias.name for alias in node.names if alias.name != "*")
    return found


def imports(path: Path) -> set[str]:
    """Return syntactic import targets, including nested and local submodule imports."""
    return _imports(_tree(Path(path)))


def _node(path):
    return "server" if path.name == "server.py" else "modules." + path.stem


def _local_target(name, known):
    name = name.lstrip(".")
    if name.startswith("modules."):
        target = name
    elif "modules." + name in known:
        target = "modules." + name
    elif name == "server":
        target = name
    else:
        return None
    return target if target in known else None


def _declared(root):
    names = set()
    app = root / "android/app/build.gradle"
    if app.is_file():
        for name in re.findall(r"""\binstall\s*\(?\s*['"]([\w.-]+)""", app.read_text(encoding="utf-8")):
            names.add(name.lower().replace("-", "_").replace(".", "_"))
    for path in root.glob("requirements*.txt"):
        for line in path.read_text(encoding="utf-8").splitlines():
            match = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)", line)
            if match and not line.lstrip().startswith("#"):
                names.add(match.group(1).lower().replace("-", "_").replace(".", "_"))
    project = root / "pyproject.toml"
    if project.is_file():
        try:
            data = tomllib.loads(project.read_text(encoding="utf-8"))
            meta = data.get("project", {})
            deps = list(meta.get("dependencies", [])) + [
                dep for group in meta.get("optional-dependencies", {}).values() for dep in group]
            for dep in deps:
                match = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)", dep)
                if match:
                    names.add(match.group(1).lower().replace("-", "_").replace(".", "_"))
        except (tomllib.TOMLDecodeError, AttributeError, TypeError):
            pass
    return names


def _slug(text):
    text = re.sub(r"!??\[([^]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"<[^>]*>|[`*_~]", "", text).lower()
    text = re.sub(r"[^\w -]", "", text, flags=re.UNICODE)
    return re.sub(r"\s+", "-", text.strip())


def _anchors(path):
    result, counts = set(), {}
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^#{1,6}\s+(.+?)\s*#*\s*$", line)
        if not match:
            continue
        base = _slug(match.group(1))
        index = counts.get(base, 0)
        counts[base] = index + 1
        result.add(base if index == 0 else f"{base}-{index}")
    return result


def inspect(root: Path, changed=()) -> dict:
    """Inspect source and routes without importing code or modifying the workspace."""
    root = Path(root).resolve()
    errors, review = [], []
    module_dir = root / "modules"
    paths = sorted(module_dir.glob("*.py")) if module_dir.is_dir() else []
    paths.append(root / "server.py")
    paths = [path for path in paths if path.is_file()]
    if not module_dir.is_dir() or not (root / "server.py").is_file():
        errors.append("运行时入口缺失：需要 modules/ 与 server.py")

    known = {_node(path) for path in paths}
    parsed, graph, external = {}, {name: set() for name in known}, set()
    for path in paths:
        name = _node(path)
        try:
            tree = _tree(path)
            parsed[name] = tree
            for target in _imports(tree):
                top = target.lstrip(".").split(".", 1)[0]
                if top in FORBIDDEN:
                    errors.append(f"运行时 {name} 禁止依赖 {top}: {target}")
                if name.startswith("modules.") and top == "server":
                    errors.append(f"模块不得反向依赖 server.py: {name} -> {target}")
                local = _local_target(target, known)
                if local:
                    graph[name].add(local)
                elif (not target.startswith(".") and top not in sys.stdlib_module_names
                      and top not in FORBIDDEN | {"modules"}):
                    external.add(top)
        except (OSError, UnicodeError, SyntaxError) as exc:
            errors.append(f"无法解析运行时源码 {path.relative_to(root).as_posix()}: {exc.__class__.__name__}")

    state, stack, cycles = {}, [], set()
    def visit(name):
        state[name] = 1
        stack.append(name)
        for target in sorted(graph.get(name, ())):
            if state.get(target) == 1:
                cycle = tuple(stack[stack.index(target):] + [target])
                cycles.add(cycle)
            elif not state.get(target):
                visit(target)
        stack.pop()
        state[name] = 2
    for name in sorted(graph):
        if not state.get(name):
            visit(name)
    errors.extend("运行时导入环: " + " -> ".join(cycle) for cycle in sorted(cycles))

    declared = _declared(root)
    missing_deps = sorted(name for name in external
                          if ALIASES.get(name, name).lower().replace("-", "_") not in declared)
    if missing_deps:
        review.append("核实运行时第三方依赖是否已声明: " + ", ".join(missing_deps))

    regressions = root / "tests/REGRESSIONS.md"
    ids, count = {}, 0
    if not regressions.is_file():
        errors.append("缺少 tests/REGRESSIONS.md")
    else:
        for number, line in enumerate(regressions.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip().startswith("| WB-"):
                continue
            cells = [cell.strip() for cell in line.split("|")[1:-1]]
            if len(cells) < 3:
                errors.append(f"回归索引第 {number} 行表格列不足")
                continue
            case = cells[0]
            count += 1
            if case in ids:
                errors.append(f"回归编号重复 {case}: 第 {ids[case]} 与 {number} 行")
            else:
                ids[case] = number
            for script in SCRIPT.findall(cells[2]):
                rel = PurePosixPath(script)
                rel = rel if rel.parts[0] == "tests" else PurePosixPath("tests") / rel
                if ".." in rel.parts or not (root / Path(*rel.parts)).is_file():
                    errors.append(f"回归 {case} 引用脚本不存在: {rel.as_posix()}")

    for rel in RUNTIME_DOCS:
        doc = root / rel
        if not doc.is_file():
            errors.append(f"缺少主导航/开发文档: {rel}")
            continue
        for target in LINK.findall(doc.read_text(encoding="utf-8")):
            parsed_url = urlsplit(target)
            if parsed_url.scheme or parsed_url.netloc:
                continue
            link_path = unquote(parsed_url.path)
            if link_path:
                dest = (doc.parent / link_path).resolve()
            else:
                dest = doc
            if not dest.is_relative_to(root) or not dest.exists():
                errors.append(f"内部路由无效: {rel} -> {target}")
            elif parsed_url.fragment and dest.suffix.lower() == ".md":
                if unquote(parsed_url.fragment) not in _anchors(dest):
                    errors.append(f"内部锚点无效: {rel} -> {target}")

    if isinstance(changed, (str, Path)):
        changed = (changed,)
    changed_paths = set()
    for item in changed:
        raw = Path(str(item).replace("\\", "/"))
        absolute = raw if raw.is_absolute() else root / raw
        try:
            changed_paths.add(absolute.resolve().relative_to(root).as_posix())
        except ValueError:
            pass
    dependency_inputs = sorted(p for p in changed_paths if (
        p.endswith((".gradle", ".gradle.kts", ".toml", ".lockfile"))
        or PurePosixPath(p).match("requirements*.txt") or p.startswith(".github/")))
    if dependency_inputs:
        review.append("构建或依赖入口有变化，请核对新增依赖、下载来源、安装成本及权限范围 " +
                      "、".join(dependency_inputs))

    changed_nodes = {_node(root / path) for path in changed_paths
                     if path == "server.py" or path.startswith("modules/") and path.endswith(".py")}
    fan_in = {target: sum(target in outgoing for outgoing in graph.values()) for target in graph}
    for name in sorted(changed_nodes & known):
        if fan_in.get(name, 0) >= 3:
            review.append(f"高引用运行时模块有变更，复核调用方: {name} ({fan_in[name]} 个直接导入者)")
        for target in sorted(graph[name] & changed_nodes):
            review.append(f"变更模块存在直接依赖关系，核对组合契约: {name} -> {target}")

    blocks = {}
    for name, tree in parsed.items():
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and len(node.body) >= 8:
                fingerprint = ast.dump(ast.Module(body=node.body, type_ignores=[]), include_attributes=False)
                blocks.setdefault(fingerprint, []).append((name, node.name))
    for matches in blocks.values():
        changed_matches = [item for item in matches if item[0] in changed_nodes]
        for left, right in combinations(matches, 2):
            if left != right and (left in changed_matches or right in changed_matches):
                review.append(f"发现同构大函数/类块待复核: {left[0]}.{left[1]} 与 {right[0]}.{right[1]}")

    return {"errors": sorted(set(errors)), "review": sorted(set(review)),
            "runtime_modules": sorted(known), "undeclared_imports": missing_deps,
            "regression_cases": count, "checked_routes": list(RUNTIME_DOCS)}
