"""Inventory every HEAD-tracked file; never include private/untracked/staged inputs."""

import ast
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    names = subprocess.check_output(['git', 'ls-tree', '-r', '--name-only', 'HEAD'], cwd=root).decode().splitlines()
    rows = []
    for name in names:
        path = root / name
        raw = path.read_bytes()
        category = ('test' if '/tests/' in name else 'python_source' if path.suffix == '.py'
                    else 'web_source' if path.suffix in {'.ts', '.tsx', '.css', '.mjs'}
                    else 'documentation' if path.suffix == '.md' else 'source_snapshot' if '/raw/' in name
                    else 'benchmark_or_report' if name.startswith('data/') else 'configuration')
        row = {'path': name, 'category': category, 'bytes': len(raw), 'sha256': sha256(raw).hexdigest()}
        if path.suffix == '.py':
            tree = ast.parse(raw.decode('utf-8-sig'))
            row['python_ast_sha256'] = sha256(ast.dump(tree).encode()).hexdigest()
            row['imports'] = sorted({n.module or '' for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
                                    | {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names})
            row['public_symbols'] = [{'name': n.name, 'line': n.lineno} for n in tree.body
                                     if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
        rows.append(row)
    payload = {'baseline_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root).decode().strip(),
               'method': 'Inventory/hashes of every HEAD-tracked file; AST structure/imports for all Python files. Raw official snapshots hashed, not altered. Untracked and user-staged files excluded.',
               'counts': dict(Counter(r['category'] for r in rows)), 'files': rows}
    out = root / 'data/reports/rag-recovery/repository-inventory.json'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'files': len(rows), 'categories': payload['counts']}))


if __name__ == '__main__':
    main()
