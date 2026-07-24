import subprocess
from pathlib import Path

def main():
    tests_dir = Path("C:/dev/repos/sws-multitool/tests")
    test_files = list(tests_dir.glob("test_*.py"))
    
    print(f"Found {len(test_files)} test files.")
    
    for tf in sorted(test_files):
        print(f"Running {tf.name}...")
        cmd = ["C:/dev/repos/sws-multitool/.venv/Scripts/pytest.exe", str(tf), "-s", "--capture=no"]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        print(f"Exit code: {res.returncode}")
        if res.returncode != 0:
            print("STDOUT:")
            print(res.stdout)
            print("STDERR:")
            print(res.stderr)
        print("-" * 40)

if __name__ == "__main__":
    main()
