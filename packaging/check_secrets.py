import sys
from pathlib import Path
sys.path.insert(0, r'E:\new projects\innodata\backend')
from devfactory.utils.secrets_scan import scan_tree
findings = scan_tree(Path(r'E:\new projects\innodata\packaging\dist_portable\DEVFACTORY'))
for f in findings:
    print(f'{f.path}:{f.kind}:{f.line}')
sys.exit(1 if findings else 0)
