#!/usr/bin/env python3
"""Print every MESSAGES list in the Python modules as one JSON object.
Read with ast, so nothing is imported or run."""
import ast
import json
import sys
from pathlib import Path

found = {}
for path in sorted(Path(__file__).resolve().parents[2].glob('*.py')):
    if path.name.startswith('test_'):
        continue
    for node in ast.parse(path.read_text(encoding='utf-8')).body:
        if (isinstance(node, ast.Assign)
                and any(getattr(t, 'id', None) == 'MESSAGES' for t in node.targets)):
            for code, text in ast.literal_eval(node.value).items():
                if code in found:
                    sys.exit(f'{path.name}: message code {code} is already used')
                found[code] = text
print(json.dumps(found, indent=2, sort_keys=True, ensure_ascii=False))
