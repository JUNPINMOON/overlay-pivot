"""Run with ordinary Python; point --qgis-python or QGIS_PYTHON at QGIS's launcher."""
import argparse
import os
from pathlib import Path
import subprocess

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--qgis-python', default=os.environ.get('QGIS_PYTHON'))
    parser.add_argument('--work-dir', type=Path)
    parser.add_argument('--dist-dir', type=Path)
    args = parser.parse_args()
    if not args.qgis_python:
        parser.error('provide --qgis-python or QGIS_PYTHON')
    root = Path(__file__).resolve().parents[1]
    work = (args.work_dir or root.parent / 'test-output').resolve()
    dist = (args.dist_dir or root.parent / 'dist').resolve()
    env = os.environ.copy()
    env.update(OVERLAY_PIVOT_TEST_WORK=str(work), OVERLAY_PIVOT_DIST=str(dist),
               OVERLAY_PIVOT_TEST_SOURCE=str(work / 'package'), PYTHONDONTWRITEBYTECODE='1',
               PYTHONIOENCODING='utf-8')
    work.mkdir(parents=True, exist_ok=True)
    dist.mkdir(parents=True, exist_ok=True)
    for name in ('build_check', 'run_tests', 'layout_test'):
        with (work / (name + '.log')).open('w', encoding='utf-8') as log:
            result = subprocess.run([args.qgis_python, str(root / 'tests' / (name + '.py'))],
                                    cwd=root, env=env, stdout=log, stderr=subprocess.STDOUT)
        print(name, 'PASS' if result.returncode == 0 else 'FAIL', flush=True)
        if result.returncode:
            raise SystemExit(result.returncode)

if __name__ == '__main__':
    main()
