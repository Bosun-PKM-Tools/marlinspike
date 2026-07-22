import os
import sys
import json
import base64
import hashlib
import traceback
import subprocess
from pathlib import Path
from typing import Dict, Any, List

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from fid.parsers.bear import parse_bear_json
import enex2obsidian

def generate_corrupt_files(temp_dir: Path) -> Dict[str, Path]:
    """Generates various edge-case and corrupt input files in temp_dir."""
    temp_dir.mkdir(parents=True, exist_ok=True)
    paths = {}

    # 1. Malformed XML ENEX
    malformed_xml_content = """<?xml version="1.0" encoding="UTF-8"?>
<en-export export-date="20251215T120000Z" application="Evernote" version="10.0">
<note>
<title>Malformed XML Note</title>
<content><![CDATA[<?xml version="1.0" encoding="UTF-8"?>
<en-note>Hello World</en-note>]]></content>
<!-- Unclosed tags intentionally -->
"""
    p = temp_dir / "malformed.enex"
    p.write_text(malformed_xml_content, encoding="utf-8")
    paths["malformed_xml"] = p

    # 2. ENEX with missing fields (No title, no content, no tags, no dates)
    missing_fields_content = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE en-export SYSTEM "http://xml.evernote.com/pub/evernote-export4.dtd">
<en-export export-date="20251215T120000Z" application="Evernote" version="10.0">
<note>
<!-- Missing title, content, created, updated -->
<note-attributes>
</note-attributes>
</note>
</en-export>
"""
    p = temp_dir / "missing_fields.enex"
    p.write_text(missing_fields_content, encoding="utf-8")
    paths["missing_fields"] = p

    # 3. ENEX with invalid base64 attachment
    invalid_b64_content = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE en-export SYSTEM "http://xml.evernote.com/pub/evernote-export4.dtd">
<en-export export-date="20251215T120000Z" application="Evernote" version="10.0">
<note>
<title>Note with Corrupt Resource</title>
<content><![CDATA[<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE en-note SYSTEM "http://xml.evernote.com/pub/enml2.dtd">
<en-note>
<en-media hash="badhash1234567890123456789012345" type="image/png"/>
</en-note>]]></content>
<resource>
<data encoding="base64">ThisIsInvalidBase64!!!!</data>
<mime>image/png</mime>
<resource-attributes>
<file-name>corrupt-frame.png</file-name>
</resource-attributes>
</resource>
</note>
</en-export>
"""
    p = temp_dir / "invalid_base64.enex"
    p.write_text(invalid_b64_content, encoding="utf-8")
    paths["invalid_base64"] = p

    # 4. ENEX with mismatched mime-type and filename extension
    mismatched_mime_content = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE en-export SYSTEM "http://xml.evernote.com/pub/evernote-export4.dtd">
<en-export export-date="20251215T120000Z" application="Evernote" version="10.0">
<note>
<title>Mismatched Mime Note</title>
<content><![CDATA[<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE en-note SYSTEM "http://xml.evernote.com/pub/enml2.dtd">
<en-note>
<en-media hash="89504e470f0a1a0a0000000d49484452" type="image/png"/>
</en-note>]]></content>
<resource>
<data encoding="base64">iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==</data>
<mime>image/png</mime>
<resource-attributes>
<file-name>mismatched.pdf</file-name>
</resource-attributes>
</resource>
</note>
</en-export>
"""
    p = temp_dir / "mismatched_mime.enex"
    p.write_text(mismatched_mime_content, encoding="utf-8")
    paths["mismatched_mime"] = p

    # 5. ENEX with raw ampersands & unclosed tags in content HTML
    raw_ampersand_content = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE en-export SYSTEM "http://xml.evernote.com/pub/evernote-export4.dtd">
<en-export export-date="20251215T120000Z" application="Evernote" version="10.0">
<note>
<title>Unescaped Content HTML Note</title>
<content><![CDATA[<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE en-note SYSTEM "http://xml.evernote.com/pub/enml2.dtd">
<en-note>
<h1>Unescaped & Unclosed Tags</h1>
<div>Company is AT&T & Verizon.</div>
<div><b>Unclosed bold text tag.
<div>Nested <i>italic without closing.</div>
</en-note>]]></content>
</note>
</en-export>
"""
    p = temp_dir / "raw_ampersand.enex"
    p.write_text(raw_ampersand_content, encoding="utf-8")
    paths["raw_ampersand"] = p

    # 6. ENEX with duplicate GUIDs and titles
    duplicate_notes_content = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE en-export SYSTEM "http://xml.evernote.com/pub/evernote-export4.dtd">
<en-export export-date="20251215T120000Z" application="Evernote" version="10.0">
<note>
<title>Duplicate Note</title>
<content><![CDATA[<?xml version="1.0" encoding="UTF-8"?>
<en-note>First instance.</en-note>]]></content>
<guid>same-guid-12345</guid>
</note>
<note>
<title>Duplicate Note</title>
<content><![CDATA[<?xml version="1.0" encoding="UTF-8"?>
<en-note>Second instance with same title and GUID.</en-note>]]></content>
<guid>same-guid-12345</guid>
</note>
</en-export>
"""
    p = temp_dir / "duplicate_notes.enex"
    p.write_text(duplicate_notes_content, encoding="utf-8")
    paths["duplicate_notes"] = p

    return paths

def run_cli_direct(args: List[str], env=None) -> tuple[int, str, str]:
    """Runs enex2obsidian.py CLI using subprocess."""
    cmd = [sys.executable, str(Path(__file__).resolve().parent.parent / "enex2obsidian.py")] + args
    actual_env = os.environ.copy()
    if env:
        actual_env.update(env)
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=actual_env)
    return res.returncode, res.stdout, res.stderr

def test_bear_cases() -> List[Dict[str, Any]]:
    results = []

    # Case 1: Missing title and text
    try:
        res = parse_bear_json({"creationDate": "2023-05-07T12:00:00Z"})
        results.append({
            "test_name": "bear_missing_title_and_text",
            "status": "passed",
            "notes": "Completed without crash",
            "output_preview": res[:100] if res else ""
        })
    except Exception as e:
        results.append({
            "test_name": "bear_missing_title_and_text",
            "status": "failed",
            "error": str(e),
            "traceback": traceback.format_exc()
        })

    # Case 2: Multi-word tags and complex nested tags
    try:
        bear_data = {
            "title": "Complex Tags Test",
            "text": "Hello. #work/meetings/project-a #chocolate cake# #another-tag #emoji/🔥 tag#",
            "creationDate": "2023-05-07T12:00:00Z"
        }
        res = parse_bear_json(bear_data)
        
        # Verify tag extractions
        passed = True
        missing_tags = []
        for expected in ["work/meetings/project-a", "chocolate cake", "another-tag", "emoji/🔥 tag"]:
            if f"- {expected}" not in res:
                passed = False
                missing_tags.append(expected)
                
        results.append({
            "test_name": "bear_complex_tags",
            "status": "passed" if passed else "failed",
            "notes": f"Missing tags: {missing_tags}" if missing_tags else "All complex tags correctly extracted",
            "output_preview": res
        })
    except Exception as e:
        results.append({
            "test_name": "bear_complex_tags",
            "status": "failed",
            "error": str(e),
            "traceback": traceback.format_exc()
        })

    # Case 3: Strange characters / Unpaired surrogates
    try:
        bear_data = {
            "title": "Bad UTF-16 surrogate test \uD83D",
            "text": "This note contains an unpaired surrogate: \uD83D. It shouldn't crash json parsing in python.",
            "creationDate": "2023-05-07T12:00:00Z"
        }
        res = parse_bear_json(bear_data)
        results.append({
            "test_name": "bear_unpaired_surrogates",
            "status": "passed",
            "notes": "Successfully parsed",
            "output_preview": res[:150]
        })
    except Exception as e:
        results.append({
            "test_name": "bear_unpaired_surrogates",
            "status": "failed",
            "error": str(e),
            "traceback": traceback.format_exc()
        })

    return results

def main():
    temp_dir = Path(__file__).resolve().parent.parent / "temp_qa_test"
    output_dir = Path(__file__).resolve().parent.parent / "temp_qa_out"
    
    # Generate test cases
    enex_paths = generate_corrupt_files(temp_dir)
    results = []

    # 1. Run Standard Note (Control Case)
    control_enex = Path(__file__).resolve().parent.parent / "sample" / "Photography Notes.enex"
    if control_enex.exists():
        # Set UTF-8 env first to prevent Windows console encoding crash
        utf8_env = os.environ.copy()
        utf8_env["PYTHONIOENCODING"] = "utf-8"
        code, stdout, stderr = run_cli_direct([str(control_enex), "-o", str(output_dir / "control")], env=utf8_env)
        
        # Verify output files
        note1 = output_dir / "control" / "Photography Notes" / "Rocket Launch Photography Notes.md"
        note2 = output_dir / "control" / "Photography Notes" / "Press Site Logistics.md"
        note3 = output_dir / "control" / "Photography Notes" / "Quick idea interview series intro.md"
        attachments = list((output_dir / "control" / "attachments").glob("*"))
        
        control_passed = (code == 0) and note1.exists() and note2.exists() and note3.exists() and len(attachments) >= 2
        results.append({
            "test_name": "enex_control_case",
            "status": "passed" if control_passed else "failed",
            "returncode": code,
            "stdout": stdout,
            "stderr": stderr,
            "notes": "Verified markdown output, attachments and links generation."
        })
    else:
        results.append({
            "test_name": "enex_control_case",
            "status": "failed",
            "error": "sample/Photography Notes.enex does not exist. Run make_sample.py first."
        })

    # 2. Run Malformed XML
    # Expectation: Python ET.parse should fail because of malformed XML, check if it crashes CLI or fails with clean message
    code, stdout, stderr = run_cli_direct([str(enex_paths["malformed_xml"]), "-o", str(output_dir / "malformed")], env={"PYTHONIOENCODING": "utf-8"})
    results.append({
        "test_name": "enex_malformed_xml",
        "status": "passed" if code != 0 and "ParseError" in stderr else "failed",
        "returncode": code,
        "stdout": stdout,
        "stderr": stderr,
        "notes": "CLI crashed as expected due to malformed XML. ET.ParseError is thrown."
    })

    # 3. Run Missing Fields
    # Expectation: Should handle missing fields cleanly, fallback to default title
    code, stdout, stderr = run_cli_direct([str(enex_paths["missing_fields"]), "-o", str(output_dir / "missing_fields")], env={"PYTHONIOENCODING": "utf-8"})
    note_path = output_dir / "missing_fields" / "missing_fields" / "Untitled Note.md"
    passed = (code == 0) and note_path.exists()
    results.append({
        "test_name": "enex_missing_fields",
        "status": "passed" if passed else "failed",
        "returncode": code,
        "stdout": stdout,
        "stderr": stderr,
        "notes": f"Fallback to Untitled Note: {note_path.exists()}"
    })

    # 4. Run Invalid Base64
    # Expectation: Should bypass base64 decode exception, skip the resource but not crash note parsing
    code, stdout, stderr = run_cli_direct([str(enex_paths["invalid_base64"]), "-o", str(output_dir / "invalid_base64")], env={"PYTHONIOENCODING": "utf-8"})
    note_path = output_dir / "invalid_base64" / "invalid_base64" / "Note with Corrupt Resource.md"
    passed = (code == 0) and note_path.exists()
    results.append({
        "test_name": "enex_invalid_base64",
        "status": "passed" if passed else "failed",
        "returncode": code,
        "stdout": stdout,
        "stderr": stderr,
        "notes": "Invalid base64 in resource block decoded and skipped without crashing."
    })

    # 5. Run Mismatched Mime
    # Expectation: Check if output file name uses extension from filename or mime type.
    code, stdout, stderr = run_cli_direct([str(enex_paths["mismatched_mime"]), "-o", str(output_dir / "mismatched_mime")], env={"PYTHONIOENCODING": "utf-8"})
    # Let's see what got written in attachments
    attachments = list((output_dir / "mismatched_mime" / "attachments").glob("*"))
    att_names = [a.name for a in attachments]
    results.append({
        "test_name": "enex_mismatched_mime",
        "status": "passed" if code == 0 and len(attachments) > 0 else "failed",
        "returncode": code,
        "stdout": stdout,
        "stderr": stderr,
        "notes": f"Generated attachments: {att_names}"
    })

    # 6. Run Raw Ampersand & Unclosed Tags
    # Expectation: XML parsers inside BeautifulSoup / markdownify should handle these gracefully.
    code, stdout, stderr = run_cli_direct([str(enex_paths["raw_ampersand"]), "-o", str(output_dir / "raw_ampersand")], env={"PYTHONIOENCODING": "utf-8"})
    note_path = output_dir / "raw_ampersand" / "raw_ampersand" / "Unescaped Content HTML Note.md"
    passed = (code == 0) and note_path.exists()
    note_content = note_path.read_text(encoding="utf-8") if passed else ""
    results.append({
        "test_name": "enex_raw_ampersand",
        "status": "passed" if passed else "failed",
        "returncode": code,
        "stdout": stdout,
        "stderr": stderr,
        "notes": "Unescaped HTML special characters parsed without crashing.",
        "has_ampersand_output": "AT&T" in note_content,
        "has_bold_output": "**Unclosed bold text tag." in note_content
    })

    # 7. Run Duplicate Note GUIDs/names
    code, stdout, stderr = run_cli_direct([str(enex_paths["duplicate_notes"]), "-o", str(output_dir / "duplicate_notes")], env={"PYTHONIOENCODING": "utf-8"})
    notes_dir = output_dir / "duplicate_notes" / "duplicate_notes"
    duplicate_files = list(notes_dir.glob("*.md")) if notes_dir.exists() else []
    results.append({
        "test_name": "enex_duplicate_notes",
        "status": "passed" if code == 0 and len(duplicate_files) == 2 else "failed",
        "returncode": code,
        "stdout": stdout,
        "stderr": stderr,
        "notes": f"Duplicate filenames handled: {[f.name for f in duplicate_files]}"
    })

    # 8. Unicode Emoji stdout crash test
    # Run WITHOUT PYTHONIOENCODING=utf-8 on standard terminal to test for UnicodeEncodeError
    # We can simulate this by running python with output redirected/piped to a non-utf8 destination, or check if the code uses system default.
    # In Windows subprocess run with text=True, stdout=PIPE, stderr=PIPE, the encoding of stdout/stderr defaults to sys.getterminalencoding() or cp1252.
    # So run_cli_direct without explicit PYTHONIOENCODING env override should crash on the emoji print!
    code_emoji, stdout_emoji, stderr_emoji = run_cli_direct([str(control_enex), "-o", str(output_dir / "emoji_crash_test")])
    emoji_crash_detected = (code_emoji != 0) and ("UnicodeEncodeError" in stderr_emoji or "UnicodeEncodeError" in stdout_emoji)
    results.append({
        "test_name": "enex_emoji_stdout_crash",
        "status": "passed" if emoji_crash_detected else "failed_but_no_crash",
        "returncode": code_emoji,
        "stdout": stdout_emoji[:100],
        "stderr": stderr_emoji[:200],
        "notes": "Verified if CLI crashes on standard Windows terminal encoding when printing emojis."
    })

    # 9. Run Bear Test Cases
    bear_results = test_bear_cases()
    results.extend(bear_results)

    # Save detailed JSON log
    output_json_path = Path("C:/Users/aewoo/.gemini/antigravity/brain/c1aeeb2a-7e3e-467e-9165-3bb7f41dbfec/scratch/qa_results.json")
    output_json_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_json_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, default=str)
        
    print(f"Results saved to {output_json_path}")

if __name__ == "__main__":
    main()
