#!/usr/bin/env python3
import sys
import io
import json
import re
import argparse
from pathlib import Path

def _configure_windows_stdio() -> None:
    """Insulate Windows shells against cp1252 crashes without mutating streams at import time."""
    if not sys.platform.startswith("win"):
        return
    if (getattr(sys.stdout, "encoding", None) or "").lower() != "utf-8" and hasattr(sys.stdout, "buffer"):
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    if (getattr(sys.stderr, "encoding", None) or "").lower() != "utf-8" and hasattr(sys.stderr, "buffer"):
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8")


from marlinspike.importers.evernote import parse_evernote_enex
from marlinspike.exporters.obsidian import export_note_to_obsidian
from marlinspike.exporters.airtable_exporter import export_canonical_to_airtable_jsonl
from marlinspike.exporters.idea_system import push_notes_to_idea_system
from marlinspike.adapters.airtable_poc import parse_airtable_json
from marlinspike.reports import generate_integrity_report
from marlinspike.adapters import registry
from marlinspike.detect import detect_source
from marlinspike.canonical.models import CanonicalNote
from marlinspike.canonical.id_generator import IdGenerator
from marlinspike.canonical.migration import migrate_notes
from marlinspike.triage import run_triage_loop

def validate_note(note) -> list[str]:
    """Validates required canonical note fields according to CANONICAL_MODEL.md and extended specs."""
    errors = []
    if not note.id:
        errors.append("Missing required field: 'id'")
    elif not re.match(r"^ID\d{7}$", note.id):
        errors.append(f"Field 'id' must follow sequential 'ID0000001' format, got '{note.id}'")
        
    if not note.title:
        errors.append("Missing required field: 'title'")
    if not note.body:
        errors.append("Missing required field: 'body'")
    if not note.created_at:
        errors.append("Missing required field: 'created_at'")
    if not note.source_system:
        errors.append("Missing required field: 'source_system'")
        
    # Extended enum validations
    allowed_lanes = ["software", "marlinspike", "access-paralegal", "podcasting", "branding"]
    if note.lane and note.lane not in allowed_lanes:
        errors.append(f"Invalid lane '{note.lane}'. Must be one of {allowed_lanes}")
        
    allowed_types = ["micro-utility", "saas", "info-product", "newsletter", "sandbox"]
    if note.type and note.type not in allowed_types:
        errors.append(f"Invalid type '{note.type}'. Must be one of {allowed_types}")
        
    allowed_states = ["Inbox", "Triage", "Enriched", "Reviewed", "Promoted", "Archived"]
    if note.workflow_state and note.workflow_state not in allowed_states:
        errors.append(f"Invalid workflow_state '{note.workflow_state}'. Must be one of {allowed_states}")
        
    allowed_tree = ["Seedling", "Sapling", "Young Tree", "Mature Tree", "Old Growth"]
    if note.tree_stage and note.tree_stage not in allowed_tree:
        errors.append(f"Invalid tree_stage '{note.tree_stage}'. Must be one of {allowed_tree}")
        
    allowed_star = ["Nebula", "Protostar", "Main Sequence", "Red Giant", "Supernova"]
    if note.star_stage and note.star_stage not in allowed_star:
        errors.append(f"Invalid star_stage '{note.star_stage}'. Must be one of {allowed_star}")
        
    return errors

import xml.etree.ElementTree as ET

def load_evernote_notes(path: Path) -> tuple[list[CanonicalNote], list[str]]:
    try:
        return parse_evernote_enex(path)
    except FileNotFoundError:
        print(f"❌ Error: File not found: '{path}'", file=sys.stderr)
        sys.exit(1)
    except ET.ParseError as e:
        print(f"❌ Error: Failed to parse Evernote ENEX XML in '{path}': {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"❌ Error: Unexpected error parsing Evernote ENEX in '{path}': {e}", file=sys.stderr)
        sys.exit(1)

def load_notes_from_json(path: Path) -> list[CanonicalNote]:
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            return [CanonicalNote.from_dict(d) for d in data]
        return [CanonicalNote.from_dict(data)]
    except FileNotFoundError:
        print(f"❌ Error: File not found: '{path}'", file=sys.stderr)
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"❌ Error: Failed to parse JSON database in '{path}': {e}", file=sys.stderr)
        sys.exit(1)
    except KeyError as e:
        print(f"❌ Error: Invalid canonical note structure in JSON '{path}': missing key {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"❌ Error: Unexpected error loading JSON database in '{path}': {e}", file=sys.stderr)
        sys.exit(1)

def save_notes_to_json(notes: list[CanonicalNote], path: Path):
    try:
        # Ensure parent directories exist
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump([n.to_dict() for n in notes], f, indent=2)
    except Exception as e:
        print(f"❌ Error: Failed to save JSON database to '{path}': {e}", file=sys.stderr)
        sys.exit(1)

def main():
    _configure_windows_stdio()
    parser = argparse.ArgumentParser(description="Marlinspike CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)
    
    # 1. Import subcommand
    import_parser = subparsers.add_parser("import", help="Import Evernote ENEX to Obsidian vault")
    import_parser.add_argument("enex_file", type=str, help="Path to raw .enex source file")
    import_parser.add_argument("-o", "--output", type=str, required=True, help="Obsidian vault output directory")
    import_parser.add_argument("--compress", action="store_true", help="Enable Pillow image downscaling (1500px)")
    
    # 2. Canonical Export subcommand
    export_parser = subparsers.add_parser("canonical-export", help="Export canonical JSON ready for Airtable ingestion")
    export_parser.add_argument("enex_file", type=str, help="Path to raw .enex source file")
    export_parser.add_argument("-o", "--output", type=str, required=True, help="Output target JSONL file path")
    
    # 3. Canonical Validate subcommand
    validate_parser = subparsers.add_parser("canonical-validate", help="Validate canonical data against specification rules")
    validate_parser.add_argument("source_file", type=str, help="Path to raw .enex or .json canonical database")
    
    # 4. Reports Adapters subcommand
    reports_parser = subparsers.add_parser("reports-adapters", help="Generate cross-adapter validation report")
    reports_parser.add_argument("--enex", type=str, required=True, help="Path to Evernote ENEX file")
    reports_parser.add_argument("--airtable", type=str, required=True, help="Path to mock Airtable JSON file")
    
    # 5. Migrate subcommand
    migrate_parser = subparsers.add_parser("migrate", help="Migrate legacy notes to the canonical Marlinspike schema")
    migrate_parser.add_argument("input_file", type=str, help="Path to legacy Evernote ENEX or canonical JSON database")
    migrate_parser.add_argument("-o", "--output", type=str, required=True, help="Output migrated JSON database path")
    migrate_parser.add_argument("--data-dir", type=str, default=None, help="Custom folder path for ID counter state")
 
    # 6. Triage subcommand
    triage_parser = subparsers.add_parser("triage", help="Run interactive metadata triage dashboard")
    triage_parser.add_argument("database_file", type=str, help="Path to canonical JSON database")
    triage_parser.add_argument("-o", "--output", type=str, required=True, help="Target file to save triaged updates")

    # 7. Push-to-idea-system subcommand
    push_parser = subparsers.add_parser(
        "push-to-idea-system",
        help="Push canonical notes to the idea-system intake API",
    )
    push_parser.add_argument(
        "source_file",
        type=str,
        help="Path to .enex or canonical .json database",
    )
    push_parser.add_argument(
        "--live",
        action="store_true",
        help="Make real HTTP requests (requires IDEA_SYSTEM_API and IDEA_SYSTEM_TOKEN env vars)",
    )
    push_parser.add_argument(
        "--api",
        type=str,
        default=None,
        metavar="URL",
        help="idea-system API base URL (overrides IDEA_SYSTEM_API env var)",
    )
    push_parser.add_argument(
        "--token",
        type=str,
        default=None,
        help="idea-system intake token (overrides IDEA_SYSTEM_TOKEN env var)",
    )

    # Crawl subcommand
    crawl_parser = subparsers.add_parser("crawl", help="Politely crawl a domain to discover and parse menus/recipes")
    crawl_parser.add_argument("domain", type=str, help="Target domain (e.g. example.com)")
    crawl_parser.add_argument("--start-url", action="append", default=[], help="Optional start URLs")
    crawl_parser.add_argument("--sitemap", action="store_true", help="Use sitemap.xml for URL discovery at scale")
    crawl_parser.add_argument("--max-pages", type=int, default=10, help="Max pages to crawl")
    crawl_parser.add_argument("--delay", type=float, default=1.0, help="Polite delay between requests (seconds)")
    crawl_parser.add_argument("--json", action="store_true", help="Emit JSON output")


    # 8. PDF Merge subcommand
    pdf_merge_parser = subparsers.add_parser("pdf-merge", help="Merge multiple PDFs into a single file")
    pdf_merge_parser.add_argument("input_files", nargs="+", type=str, help="Paths to input PDF files")
    pdf_merge_parser.add_argument("-o", "--output", type=str, required=True, help="Path to output PDF file")

    # 9. PDF Split subcommand
    pdf_split_parser = subparsers.add_parser("pdf-split", help="Split a PDF by page ranges (e.g. '1-3, 5-7')")
    pdf_split_parser.add_argument("input_file", type=str, help="Path to input PDF file")
    pdf_split_parser.add_argument("--ranges", type=str, required=True, help="Page ranges, e.g. '1-3, 5-7'")
    pdf_split_parser.add_argument("-o", "--output-prefix", type=str, required=True, help="Prefix for output PDF files")

    # 10. PDF Extract subcommand
    pdf_extract_parser = subparsers.add_parser("pdf-extract", help="Extract specific pages from a PDF")
    pdf_extract_parser.add_argument("input_file", type=str, help="Path to input PDF file")
    pdf_extract_parser.add_argument("--pages", type=str, required=True, help="Specific pages to extract, e.g. '2, 4, 8-10'")
    pdf_extract_parser.add_argument("-o", "--output", type=str, required=True, help="Path to output PDF file")

    # 11. PDF Compress subcommand
    pdf_compress_parser = subparsers.add_parser("pdf-compress", help="Compress PDF image resolutions to shrink file size")
    pdf_compress_parser.add_argument("input_file", type=str, help="Path to input PDF file")
    pdf_compress_parser.add_argument("-o", "--output", type=str, required=True, help="Path to output PDF file")
    pdf_compress_parser.add_argument("--max-dim", type=int, default=1500, help="Maximum image width/height resolution")
    pdf_compress_parser.add_argument("--quality", type=int, default=75, help="Image compression quality (1-100)")

    # 12. OCR subcommand
    ocr_parser = subparsers.add_parser("ocr", help="Extract text from an image or scanned PDF using Tesseract OCR (requires Tesseract binary; resource-heavy)")
    ocr_parser.add_argument("input_file", type=str, help="Path to image or scanned PDF file")
    ocr_parser.add_argument("-o", "--output", type=str, help="Path to output text file (prints to stdout if omitted)")
    ocr_parser.add_argument("-l", "--lang", type=str, default="eng", help="OCR language(s), e.g. 'eng', 'eng+fra'")
    ocr_parser.add_argument("--config", type=str, default="", help="Extra Tesseract configuration flags")
    ocr_parser.add_argument("--dpi", type=int, default=150, help="DPI for rasterizing PDF pages")
    ocr_parser.add_argument("--tesseract-path", type=str, help="Custom path to the Tesseract executable")

    # 13. Sniff subcommand
    sniff_parser = subparsers.add_parser("sniff", help="Detect the likely PKM source format of a file or directory")
    sniff_parser.add_argument("path", type=str, help="Path to a file or directory to inspect")
    sniff_parser.add_argument("--json", action="store_true", help="Output machine-readable JSON")

    # 14. Parse subcommand
    parse_cmd_parser = subparsers.add_parser("parse", help="Detect and parse a PKM source into canonical notes")
    parse_cmd_parser.add_argument("path", type=str, help="Path to a file or directory to parse")
    parse_cmd_parser.add_argument("--json", action="store_true", help="Print full canonical notes as JSON instead of a summary")

    search_parser = subparsers.add_parser("search", help="Query local notes semantically using vector database or FTS fallback")
    search_parser.add_argument("query", type=str, help="Semantic query search text")
    search_parser.add_argument("--db", type=str, default="data/ideas.db", help="Path to local SQLite database file")
    search_parser.add_argument("--limit", type=int, default=5, help="Maximum number of search results to return")

    stats_parser = subparsers.add_parser("stats", help="Display local vault statistics")
    stats_parser.add_argument("--db", type=str, default="data/ideas.db", help="Path to local SQLite database file")

    clean_parser = subparsers.add_parser("clean", help="Prune indexes and optimize SQLite file storage size")
    clean_parser.add_argument("--db", type=str, default="data/ideas.db", help="Path to local SQLite database file")

    args = parser.parse_args()
    
    if args.command == "import":
        print(f"📖 Importing Evernote Notes from {args.enex_file}...")
        notes, warnings = load_evernote_notes(Path(args.enex_file))
        for w in warnings:
            print(f"⚠️ Warning: {w}")
            
        print(f"💾 Saving notes into Obsidian Vault at {args.output}...")
        from marlinspike.exporters.obsidian import build_id_to_filename_map
        id_map = build_id_to_filename_map(args.output, notes)
        
        for note in notes:
            path = export_note_to_obsidian(args.output, note, compress_images=args.compress, id_map=id_map)
            print(f"✅ Exported: {path.name}")
            
        print(f"🚀 Finished converting {len(notes)} notes successfully!")
        
    elif args.command == "canonical-export":
        print(f"📊 Creating Airtable canonical export from {args.enex_file}...")
        notes, warnings = load_evernote_notes(Path(args.enex_file))
        export_canonical_to_airtable_jsonl(notes, Path(args.output))
        print(f"✅ Generated Airtable-ready JSONL: {args.output}")
        
    elif args.command == "canonical-validate":
        print(f"🔍 Validating notes from {args.source_file} against specs...")
        if args.source_file.endswith(".json"):
            notes = load_notes_from_json(Path(args.source_file))
        else:
            notes, _ = load_evernote_notes(Path(args.source_file))
            
        total_errors = 0
        for note in notes:
            errors = validate_note(note)
            if errors:
                print(f"❌ Note '{note.title}' (ID: {note.id}) is INVALID:")
                for err in errors:
                    print(f"   - {err}")
                total_errors += len(errors)
        if total_errors == 0:
            print("✅ All notes are 100% compliant with Canonical Model & Marlinspike specifications!")
        else:
            print(f"❌ Validation failed with {total_errors} errors.")
            sys.exit(1)
            
    elif args.command == "reports-adapters":
        print("📊 Compiling cross-adapter data integrity report...")
        ev_notes, _ = load_evernote_notes(Path(args.enex))
        
        try:
            with open(args.airtable, "r", encoding="utf-8") as f:
                at_content = f.read()
        except FileNotFoundError:
            print(f"❌ Error: Airtable file not found: '{args.airtable}'", file=sys.stderr)
            sys.exit(1)
        except Exception as e:
            print(f"❌ Error: Failed to read Airtable file: {e}", file=sys.stderr)
            sys.exit(1)
            
        try:
            at_notes = parse_airtable_json(at_content)
        except Exception as e:
            print(f"❌ Error: Failed to parse Airtable JSON: {e}", file=sys.stderr)
            sys.exit(1)
        
        report = generate_integrity_report(ev_notes, at_notes)
        print(report)
        
    elif args.command == "migrate":
        print(f"🔄 Migrating {args.input_file} to canonical Marlinspike schema...")
        if args.input_file.endswith(".json"):
            notes = load_notes_from_json(Path(args.input_file))
        else:
            notes, _ = load_evernote_notes(Path(args.input_file))
            
        data_dir = Path(args.data_dir) if args.data_dir else None
        id_gen = IdGenerator(data_dir=data_dir)
        migrated = migrate_notes(notes, id_gen)
        
        save_notes_to_json(migrated, Path(args.output))
        print(f"✅ Successfully migrated and saved {len(migrated)} notes to {args.output}!")
        
    elif args.command == "triage":
        print(f"🛠️ Starting Triage loop for {args.database_file}...")
        notes = load_notes_from_json(Path(args.database_file))

        triaged_notes = run_triage_loop(notes)
        save_notes_to_json(triaged_notes, Path(args.output))
        print(f"💾 Changes successfully saved to {args.output}!")

    elif args.command == "push-to-idea-system":
        if args.source_file.endswith(".json"):
            notes = load_notes_from_json(Path(args.source_file))
        else:
            notes, warnings = load_evernote_notes(Path(args.source_file))
            for w in warnings:
                print(f"⚠️ Warning: {w}")

        mode_label = "LIVE" if args.live else "DRY RUN"
        print(f"📤 Pushing {len(notes)} note(s) to idea-system [{mode_label}]...")

        try:
            results = push_notes_to_idea_system(
                notes,
                live=args.live,
                api_base=args.api,
                token=args.token,
            )
        except EnvironmentError as e:
            print(f"❌ Configuration error: {e}", file=sys.stderr)
            sys.exit(1)

        succeeded = sum(1 for r in results if r.success)
        failed = len(results) - succeeded

        for r in results:
            if r.success:
                status = f"HTTP {r.status_code}" if r.status_code else "queued (dry run)"
                print(f"  ✅ {r.title} ({r.note_id}) → {status}")
            else:
                print(f"  ❌ {r.title} ({r.note_id}) → {r.status_code or ''} {r.error or ''}")

        print(f"\n{'✅' if failed == 0 else '⚠️'} {succeeded}/{len(results)} notes pushed successfully.")
        if failed:
            sys.exit(1)

    elif args.command == "pdf-merge":
        from marlinspike.utils.pdf_tools import merge_pdfs
        print(f"Merging {len(args.input_files)} PDF files into {args.output}...")
        merge_pdfs(args.input_files, args.output)
        print("✅ Merge complete!")

    elif args.command == "pdf-split":
        from marlinspike.utils.pdf_tools import split_pdf
        print(f"Splitting PDF {args.input_file} by ranges '{args.ranges}' with prefix '{args.output_prefix}'...")
        split_pdf(args.input_file, args.ranges, args.output_prefix)
        print("✅ Split complete!")

    elif args.command == "pdf-extract":
        from marlinspike.utils.pdf_tools import extract_pages
        print(f"Extracting pages '{args.pages}' from {args.input_file} to {args.output}...")
        try:
            extract_pages(args.input_file, args.pages, args.output)
            print("✅ Extraction complete!")
        except Exception as e:
            print(f"❌ Error extracting pages: {e}", file=sys.stderr)
            sys.exit(1)

    elif args.command == "pdf-compress":
        from marlinspike.utils.pdf_tools import compress_pdf
        print(f"Compressing PDF {args.input_file} (max_dim={args.max_dim}, quality={args.quality}) into {args.output}...")
        compress_pdf(args.input_file, args.output, max_dim=args.max_dim, quality=args.quality)
        print("✅ Compression complete!")

    elif args.command == "ocr":
        from marlinspike.utils.ocr import extract_text
        print(f"Performing OCR on {args.input_file} (lang={args.lang})...")
        try:
            text = extract_text(
                args.input_file,
                lang=args.lang,
                config=args.config,
                dpi=args.dpi,
                tesseract_cmd=args.tesseract_path
            )
            if args.output:
                with open(args.output, "w", encoding="utf-8") as f:
                    f.write(text)
                print(f"✅ OCR text saved to {args.output}")
            else:
                print("\n--- OCR Text Output ---")
                print(text)
                print("-----------------------")
        except Exception as e:
            print(f"❌ OCR failed: {e}", file=sys.stderr)
            sys.exit(1)

    elif args.command == "sniff":
        result = detect_source(args.path)
        if args.json:
            print(json.dumps({"path": args.path, **result.to_dict()}, indent=2))
        else:
            print(f"🔎 Sniffing {args.path}...")
            print(f"   Detected type:  {result.kind}")
            print(f"   Confidence:     {result.confidence}")
            print(f"   Likely parser:  {result.parser_path or '(none — no PKM importer registered for this format)'}")
            print(f"   Reason:         {result.reason}")

    elif args.command == "parse":
        result = detect_source(args.path)

        if result.kind == "canonical":
            notes = load_notes_from_json(Path(args.path))
        elif result.registry_key:
            importer = registry.get_importer(result.registry_key)
            try:
                notes = importer({"path": args.path})
            except Exception as e:
                print(f"❌ Error: Failed to parse '{args.path}' as {result.kind}: {e}", file=sys.stderr)
                sys.exit(1)
        else:
            print(f"❌ No canonical note importer available for detected format '{result.kind}'.", file=sys.stderr)
            print(f"   Reason: {result.reason}", file=sys.stderr)
            print(f"   Run 'marlinspike sniff {args.path}' for details.", file=sys.stderr)
            sys.exit(1)

        if args.json:
            print(json.dumps([n.to_dict() for n in notes], indent=2))
        else:
            print(f"📄 Parsed {args.path} as '{result.kind}' ({result.confidence} confidence)")
            print(f"✅ {len(notes)} note(s) extracted:\n")
            for note in notes[:20]:
                print(f"  [{note.id}] {note.title}  (source: {note.source_system}, lane: {note.lane or 'unassigned'})")
            if len(notes) > 20:
                print(f"  ... and {len(notes) - 20} more")

    elif args.command == "search":
        from marlinspike.search import LocalSearchEngine
        engine = LocalSearchEngine(args.db)
        # Rebuild index to guarantee sync
        engine.rebuild_index()
        results = engine.search(args.query, limit=args.limit)
        print(f"🔍 Searching local database '{args.db}' for: '{args.query}'...\n")
        if not results:
            print("  No matching notes found.")
        else:
            for idx, r in enumerate(results, 1):
                score = r.get("search_score", 0.0)
                print(f"  [{idx}] {r.get('title')} ({r.get('id')}) — Match: {score:.4f}")
                blurb = r.get("blurb") or r.get("body", "")[:120] + "..."
                print(f"      \"{blurb}\"")
                print(f"      Yarn: {r.get('lane') or 'unassigned'} | State: {r.get('workflow_state')}\n")

    elif args.command == "stats":
        from marlinspike.search import LocalSearchEngine
        engine = LocalSearchEngine(args.db)
        stats = engine.get_stats()
        print(f"📊 Kikr Vault Statistics for '{args.db}':")
        print(f"  - Total Notes:      {stats.get('total_notes')}")
        print(f"  - Unique Tags:      {stats.get('unique_tags')}")
        print(f"  - Total Word Count: {stats.get('total_words')} words")
        print(f"  - File Size:        {stats.get('file_size_kb')} KB")
        print(f"  - Yarns Distribution:")
        for lane, count in stats.get("lanes_distribution", {}).items():
            print(f"      * {lane}: {count}")

    elif args.command == "clean":
        from marlinspike.search import LocalSearchEngine
        engine = LocalSearchEngine(args.db)
        print(f"🧹 Optimizing local database index at '{args.db}'...")
        success = engine.optimize_db()
        if success:
            print("  - Index optimized and defragmented.")
            print("  - SQLite VACUUM completed successfully. Reclaimed free disk space.")
        else:
            print("  ⚠️ Database cleaning finished with minor warnings.")

    elif args.command == "crawl":
        if getattr(args, "sitemap", False):
            from marlinspike.spiders.sitemap_spider import SitemapSpider
            spider = SitemapSpider(
                domain=args.domain,
                delay_seconds=args.delay,
                max_pages=args.max_pages,
            )
            print(f"🗺️ Launching Sitemap Spider for domain '{args.domain}' (max_pages={args.max_pages}, delay={args.delay}s)...")
        else:
            from marlinspike.spiders.generic_spider import GenericMenuSpider
            spider = GenericMenuSpider(
                domain=args.domain,
                start_urls=args.start_url if args.start_url else None,
                delay_seconds=args.delay,
                max_pages=args.max_pages,
            )
            print(f"🕷️ Launching Menu Spider for domain '{args.domain}' (max_pages={args.max_pages}, delay={args.delay}s)...")

        notes = spider.crawl()
        if args.json:
            print(json.dumps([n.to_dict() for n in notes], indent=2))
        else:
            print(f"✅ Crawl complete: {len(notes)} menu/recipe item(s) extracted across {len(spider.visited_urls)} page(s):")
            for note in notes[:20]:
                print(f"  - [{note.id}] {note.title} (source: {note.source_system})")

if __name__ == "__main__":
    main()
