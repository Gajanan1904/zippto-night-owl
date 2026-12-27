"""Static code checks, PySpark-free UI import verification, notebook validation, and privacy scan."""

from __future__ import annotations

import ast
import json
import py_compile
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PYTHON_DIRS = ("config", "src", "streamlit_app", "ui", "tests", "scripts")
UI_ENTRYPOINTS = [
    ROOT / "streamlit_app" / "app.py",
    *sorted((ROOT / "streamlit_app" / "views").glob("*.py")),
]

# Secret & sensitive data patterns prohibited anywhere in tracked code/snapshots/notebooks/docs
SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Neon endpoint host", re.compile(r"ep-[a-z0-9-]+\.[a-z0-9.-]*neon\.tech", re.IGNORECASE)),
    ("Neon credential token", re.compile(r"\bnpg_[A-Za-z0-9]{6,}\b")),
    ("PostgreSQL password URI", re.compile(r"postgres(?:ql)?://[^<\s:\"'{]+:(?![<{])[^<\s@\"'{]+@")),
    ("Gemini API key literal", re.compile(r"\bAIza[0-9A-Za-z\-_]{20,}\b")),
    ("OpenAI API key literal", re.compile(r"\bsk-[A-Za-z0-9\-_]{20,}\b")),
)


def _iter_python_files() -> list[Path]:
    files: list[Path] = []
    root_entry = ROOT / "run_pipeline.py"
    if root_entry.exists():
        files.append(root_entry)
    for rel_dir in PYTHON_DIRS:
        base = ROOT / rel_dir
        if base.exists():
            files.extend(
                sorted(
                    p
                    for p in base.rglob("*.py")
                    if "__pycache__" not in p.parts and ".venv" not in p.parts
                )
            )
    return files


def check_syntax_and_compile(py_files: list[Path]) -> list[str]:
    errors: list[str] = []
    for path in py_files:
        try:
            src = path.read_text(encoding="utf-8")
            ast.parse(src, filename=str(path))
            py_compile.compile(str(path), doraise=True)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"Compile/AST error in {path.relative_to(ROOT)}: {exc}")
    return errors


def _module_to_path(module_name: str) -> Path | None:
    parts = module_name.split(".")
    candidate = ROOT.joinpath(*parts)
    if candidate.with_suffix(".py").exists():
        return candidate.with_suffix(".py")
    if (candidate / "__init__.py").exists():
        return candidate / "__init__.py"
    return None


def _collect_runtime_imports(tree: ast.AST) -> list[str]:
    """Extract module names imported outside `if TYPE_CHECKING:` guards."""
    modules: list[str] = []

    class _Visitor(ast.NodeVisitor):
        def visit_If(self, node: ast.If) -> None:
            test = node.test
            is_type_checking = (isinstance(test, ast.Name) and test.id == "TYPE_CHECKING") or (
                isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"
            )
            if is_type_checking:
                for stmt in node.orelse:
                    self.visit(stmt)
                return
            self.generic_visit(node)

        def visit_Import(self, node: ast.Import) -> None:
            for alias in node.names:
                modules.append(alias.name)

        def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
            if node.module:
                modules.append(node.module)

    _Visitor().visit(tree)
    return modules


def check_streamlit_no_runtime_pyspark() -> list[str]:
    """Walk all local imports reachable from Streamlit entrypoints and forbid runtime pyspark."""
    errors: list[str] = []
    visited: set[Path] = set()
    queue: list[Path] = [p for p in UI_ENTRYPOINTS if p.exists()]

    while queue:
        current = queue.pop()
        if current in visited:
            continue
        visited.add(current)
        tree = ast.parse(current.read_text(encoding="utf-8"), filename=str(current))
        for mod in _collect_runtime_imports(tree):
            if mod == "pyspark" or mod.startswith("pyspark."):
                errors.append(
                    f"Runtime PySpark import '{mod}' reachable from Streamlit UI in {current.relative_to(ROOT)}"
                )
            elif mod.startswith(("config.", "src.", "streamlit_app.", "ui.")):
                target = _module_to_path(mod)
                if target and target not in visited:
                    queue.append(target)
    return errors


def check_notebooks() -> list[str]:
    errors: list[str] = []
    nb_dir = ROOT / "notebooks"
    if not nb_dir.exists():
        return ["notebooks/ directory missing"]
    notebooks = sorted(nb_dir.glob("*.ipynb"))
    if not notebooks:
        return ["No .ipynb notebooks found in notebooks/"]
    for nb_path in notebooks:
        try:
            payload = json.loads(nb_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"Invalid JSON in {nb_path.relative_to(ROOT)}: {exc}")
            continue
        if payload.get("nbformat") != 4:
            errors.append(f"Unsupported nbformat in {nb_path.relative_to(ROOT)}")
        cells = payload.get("cells", [])
        code_cells = [c for c in cells if c.get("cell_type") == "code"]
        if len(code_cells) < 3:
            errors.append(f"{nb_path.relative_to(ROOT)} has fewer than 3 code cells ({len(code_cells)})")
        for idx, cell in enumerate(code_cells):
            src = "".join(cell.get("source", []))
            try:
                ast.parse(src, filename=f"{nb_path.name}#code_{idx}")
            except SyntaxError as exc:
                errors.append(f"Syntax error in {nb_path.name} cell {idx}: {exc}")
    return errors


def check_offline_snapshot_and_privacy() -> list[str]:
    errors: list[str] = []
    snap_path = ROOT / "streamlit_app" / "data" / "offline_demo_snapshot.json"
    if not snap_path.exists():
        return [f"Missing offline snapshot: {snap_path.relative_to(ROOT)}"]

    raw_text = snap_path.read_text(encoding="utf-8")
    pii_match = re.search(r"C\d{5,}|O\d{6,}|neondb_owner|@gmail", raw_text)
    if pii_match:
        errors.append(f"Prohibited PII/credential pattern '{pii_match.group(0)}' found in offline snapshot")

    snap = json.loads(raw_text)
    required_keys = {
        "executive_kpis",
        "waterfall",
        "mandatory_questions",
        "stores",
        "hourly_store_aggregates",
        "hourly_matrix_night",
        "hourly_matrix_all",
        "city_scorecard",
        "city_daily_trends",
        "store_performance",
        "store_night_hour_zeros",
        "customer_segments_by_city",
        "night_frequency_by_city",
        "experiment_analysis",
        "basket_diagnostics",
        "delay_vs_refund",
        "weekly_trajectory",
        "city_experiment_breakdown",
        "recommendations",
        "audit_log",
    }
    missing = sorted(required_keys - set(snap.keys()))
    if missing:
        errors.append(f"Offline snapshot missing keys: {missing}")

    tests = snap.get("experiment_analysis", {}).get("tests", {})
    if "cannibalization_sensitivity" not in tests or len(tests["cannibalization_sensitivity"]) < 3:
        errors.append("Offline snapshot missing Phase 1 cannibalization_sensitivity results")
    if float(tests.get("day_orders_p", 0.0)) < 0.05:
        errors.append("Unexpected day_orders_p < 0.05 in offline snapshot")
    return errors


def check_ui_icons() -> list[str]:
    """Deterministically verify every referenced Lucide SVG icon name exists in `ui.icons._PATHS`."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from ui.icons import _PATHS
    from ui.tokens import SEMANTIC_TONES

    known = set(_PATHS.keys())
    errors: list[str] = []

    for tone, spec in SEMANTIC_TONES.items():
        ic = spec.get("icon", "")
        if ic not in known:
            errors.append(f"Unknown icon {ic!r} in ui.tokens.SEMANTIC_TONES[{tone!r}]")

    icon_kw_names = {"icon_name", "status_icon", "secondary_icon"}
    for base_dir in ("streamlit_app", "ui"):
        for py_path in sorted((ROOT / base_dir).rglob("*.py")):
            if "__pycache__" in py_path.parts:
                continue
            rel = py_path.relative_to(ROOT)
            src = py_path.read_text(encoding="utf-8")
            tree = ast.parse(src, filename=str(py_path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    func_name = (
                        node.func.id
                        if isinstance(node.func, ast.Name)
                        else (node.func.attr if isinstance(node.func, ast.Attribute) else "")
                    )
                    if func_name == "svg_icon" and node.args and isinstance(node.args[0], ast.Constant):
                        ic_val = node.args[0].value
                        if isinstance(ic_val, str) and ic_val not in known:
                            errors.append(f"Missing icon {ic_val!r} in {rel}:{node.lineno}")
                    for kw in node.keywords:
                        if kw.arg in icon_kw_names and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                            if kw.value.value not in known:
                                errors.append(f"Missing icon {kw.value.value!r} in {rel}:{kw.lineno}")
                elif isinstance(node, ast.Dict):
                    for k_node, v_node in zip(node.keys, node.values):
                        if (
                            isinstance(k_node, ast.Constant)
                            and k_node.value == "icon"
                            and isinstance(v_node, ast.Constant)
                            and isinstance(v_node.value, str)
                            and v_node.value not in known
                        ):
                            errors.append(f"Missing icon {v_node.value!r} in {rel}:{v_node.lineno}")
    return errors


def check_secrets_across_repo() -> list[str]:
    errors: list[str] = []
    scan_roots = ("config", "src", "streamlit_app", "ui", "tests", "scripts", "docs", "reports", "notebooks", "sql", "powerbi", ".github")
    candidates: list[Path] = [
        p
        for p in (
            ROOT / "README.md",
            ROOT / ".env.example",
            ROOT / "AUDIT.md",
            ROOT / "PLAN.md",
            ROOT / "CHANGELOG.md",
        )
        if p.exists()
    ]
    for rel in scan_roots:
        p = ROOT / rel
        if p.exists():
            candidates.extend(
                f for f in p.rglob("*")
                if f.is_file() and f.suffix in {".py", ".md", ".sql", ".json", ".ipynb", ".yml", ".yaml", ".toml"}
                and "__pycache__" not in f.parts
            )

    for file_path in candidates:
        text = file_path.read_text(encoding="utf-8", errors="ignore")
        for label, pattern in SECRET_PATTERNS:
            if pattern.search(text):
                errors.append(f"Secret scan hit ({label}) in {file_path.relative_to(ROOT)}")

    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for required_ignore in (".env", "data/raw/*", "*.parquet", ".streamlit/secrets.toml"):
        if required_ignore not in gitignore:
            errors.append(f".gitignore missing essential exclusion: {required_ignore}")
    return errors


def check_sql_and_requirements() -> list[str]:
    errors: list[str] = []
    sql_files = sorted((ROOT / "sql").glob("*.sql"))
    if len(sql_files) < 4:
        errors.append(f"Expected >= 4 SQL files in sql/, found {len(sql_files)}")
    for sql_file in sql_files:
        if not sql_file.read_text(encoding="utf-8").strip():
            errors.append(f"Empty SQL file: {sql_file.relative_to(ROOT)}")

    runtime_reqs = (ROOT / "requirements.txt").read_text(encoding="utf-8").lower()
    if "pyspark" in runtime_reqs:
        errors.append("requirements.txt must NOT include pyspark (keep in requirements-etl.txt only)")
    if not (ROOT / ".env.example").exists():
        errors.append(".env.example is missing")
    return errors


def main() -> int:
    py_files = _iter_python_files()
    all_errors: list[str] = []
    all_errors.extend(check_syntax_and_compile(py_files))
    all_errors.extend(check_streamlit_no_runtime_pyspark())
    all_errors.extend(check_ui_icons())
    all_errors.extend(check_notebooks())
    all_errors.extend(check_offline_snapshot_and_privacy())
    all_errors.extend(check_secrets_across_repo())
    all_errors.extend(check_sql_and_requirements())

    if all_errors:
        print("REPOSITORY HYGIENE CHECKS FAILED:")
        for err in all_errors:
            print(f"  - {err}")
        return 1

    print(
        f"REPOSITORY HYGIENE CHECKS PASSED: {len(py_files)} Python files compiled, "
        "0 runtime PySpark imports in UI, all SVG icons verified, 3 notebooks verified, privacy/secret scan clean."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
