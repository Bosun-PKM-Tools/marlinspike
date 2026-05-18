import os
import re
from pathlib import Path
import sys

# Ensure UTF-8 output on Windows terminals
if sys.stdout.encoding != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')

def verify_naming_consistency(repo_root: Path) -> int:
    errors = 0
    forbidden_terms = ["Evernote Bridge"]
    
    print("Checking naming consistency...")
    for root, dirs, files in os.walk(repo_root):
        if "node_modules" in root or ".git" in root or "__pycache__" in root:
            continue
            
        for file in files:
            if not file.endswith(('.md', '.py', '.jsx', '.html', '.txt')):
                continue
            if file in ['IDENTITY.md', 'verify_repo.py', 'HISTORY_AND_NOTES.md']:
                continue
                
            filepath = Path(root) / file
            try:
                content = filepath.read_text(encoding='utf-8', errors='ignore')
                for term in forbidden_terms:
                    if term in content:
                        print(f"❌ Found forbidden legacy term '{term}' in {filepath.relative_to(repo_root)}")
                        errors += 1
            except Exception as e:
                pass
                
    if errors == 0:
        print("✅ Naming consistency checks passed.")
    return errors

def verify_internal_doc_links(repo_root: Path) -> int:
    errors = 0
    docs_dir = repo_root / "docs"
    
    print("Checking internal documentation links...")
    link_pattern = re.compile(r'\[.+?\]\((.*?\.md)\)')
    
    for root, _, files in os.walk(docs_dir):
        for file in files:
            if not file.endswith('.md'):
                continue
                
            filepath = Path(root) / file
            content = filepath.read_text(encoding='utf-8')
            links = link_pattern.findall(content)
            
            for link in links:
                if link.startswith("http") or link.startswith("file://"):
                    continue
                
                target_path = (filepath.parent / link).resolve()
                if not target_path.exists():
                    print(f"❌ Broken relative link '{link}' found in {filepath.relative_to(repo_root)}")
                    errors += 1

    if errors == 0:
        print("✅ Internal doc links check passed.")
    return errors

def main():
    repo_root = Path(__file__).resolve().parent.parent
    total_errors = 0
    total_errors += verify_naming_consistency(repo_root)
    total_errors += verify_internal_doc_links(repo_root)
    
    if total_errors > 0:
        print(f"\nFailed with {total_errors} errors.")
        sys.exit(1)
    else:
        print("\nAll verification checks passed!")
        sys.exit(0)

if __name__ == "__main__":
    main()
