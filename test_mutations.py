"""Check specific regressions using isolated copies."""
import subprocess
import sys
import tempfile
from pathlib import Path

base = Path(__file__).resolve().parent


def verify(source, suite, changes):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        (path/"test_stats.py").write_bytes(suite)
        caught = 0
        for title, old, new in [("control", "", "")] + changes:
            if old:
                assert source.count(old) == 1, (title, old)
            (path/"stats.py").write_bytes(source.replace(old,new).encode())
            result = subprocess.run([sys.executable, "-I", "-B", "test_stats.py"],
                                    cwd=tmp, capture_output=True, timeout=30)
            if result.returncode:
                assert old and b"AssertionError" in result.stderr and b"SyntaxError" not in result.stderr, result.stderr
                caught += 1
            print(title, "detected" if result.returncode else "passed")
        return caught


if __name__ == "__main__":
    mutations = [
        ("zero TPS","st['n']/st['d']","0"),
        ("zero cache","100*cache/n","0"),
        ("include tool time","k.endswith(('_output', '_end'))","False"),
        ("include subagents","and agent_path is null",""),
        ("show 5h for Pro","if plan == 'plus'","if True"),
        ("archive collision","rows[0][2] != rows[1][2]","False"),
        ("unbounded scan","batch = 16","batch = 1000"),
        ("skip continuation","offset+batch if more else 0","0"),
        ("ignore early stop","if updated < (best-1)*1000:","if False:")
    ]
    assert verify((base/"stats.py").read_text(encoding="utf8"),
                  (base/"test_stats.py").read_bytes(), mutations) == len(mutations)
