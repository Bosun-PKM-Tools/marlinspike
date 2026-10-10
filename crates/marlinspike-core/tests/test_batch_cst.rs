//! Atomic batch CST mutations: multi-op parse-once, descending-offset apply.

use std::fs;
use std::path::PathBuf;

use marlinspike_core::{
    apply_batch_mutations, apply_batch_mutations_to_path, find_transclusions, parse, write_atomic,
    BatchError, Operation, TaskState,
};

const DOC: &str = "\
Keep trailing  \n\
\t:::logbook:agenda[2026-09-16]:::\n\
- [ ] pending @due(2026-09-16) [[Harbor Log]]\n\
- [/] active child\n\
:::lore:excerpt[ch-3]:::\n\
";

fn task_starts(source: &str) -> Vec<usize> {
    parse(source)
        .syntax()
        .descendants_with_tokens()
        .filter_map(|el| el.into_token())
        .filter(|t| t.kind().is_task())
        .map(|t| u32::from(t.text_range().start()) as usize)
        .collect()
}

fn temp_note(name: &str) -> PathBuf {
    let mut path = std::env::temp_dir();
    path.push(format!(
        "marlinspike-batch-{}-{}-{name}",
        std::process::id(),
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .expect("time")
            .as_nanos()
    ));
    path
}

#[test]
fn batch_toggles_and_transclusion_in_one_pass() {
    let tasks = task_starts(DOC);
    assert_eq!(tasks.len(), 2);
    let found = find_transclusions(DOC);
    assert_eq!(found.len(), 2);

    let ops = [
        Operation::ToggleTask {
            byte_offset: tasks[0],
            target: TaskState::Completed,
        },
        Operation::ToggleTask {
            byte_offset: tasks[1],
            target: TaskState::Blocked,
        },
        Operation::ReplaceTransclusion {
            byte_offset: found[0].byte_range.start,
            new_block: ":::logbook:agenda[2026-09-17]:::".into(),
        },
        Operation::ReplaceTransclusion {
            byte_offset: found[1].byte_range.start,
            new_block: ":::lore:excerpt[ch-4]:::".into(),
        },
    ];

    let out = apply_batch_mutations(DOC, &ops).expect("batch");

    assert!(out.contains("- [x] pending @due(2026-09-16) [[Harbor Log]]"));
    assert!(out.contains("- [!] active child"));
    assert!(out.contains("\t:::logbook:agenda[2026-09-17]:::\n"));
    assert!(out.contains(":::lore:excerpt[ch-4]:::\n"));
    assert!(!out.contains(":::logbook:agenda[2026-09-16]:::"));
    assert!(!out.contains(":::lore:excerpt[ch-3]:::"));
    assert!(out.contains("Keep trailing  \n"));
    assert!(out.ends_with('\n'));
    assert_eq!(parse(&out).to_source(), out);
}

#[test]
fn untouched_spans_remain_byte_exact() {
    let tasks = task_starts(DOC);
    let found = find_transclusions(DOC);
    let agenda = &found[0];
    let new_agenda = ":::logbook:agenda[today]:::";

    let out = apply_batch_mutations(
        DOC,
        &[
            Operation::ToggleTask {
                byte_offset: tasks[0],
                target: TaskState::Cancelled,
            },
            Operation::ReplaceTransclusion {
                byte_offset: agenda.byte_range.start,
                new_block: new_agenda.into(),
            },
        ],
    )
    .expect("batch");

    // Prefix before the first edit site (agenda core) is unchanged.
    assert_eq!(
        &out[..agenda.byte_range.start],
        &DOC[..agenda.byte_range.start]
    );

    // Between agenda end and first task: length-neutral relative to original
    // after accounting for agenda growth — verify sibling task line's tag/wikilink
    // and the second task / second transclusion cores survive exactly.
    assert!(out.contains("@due(2026-09-16) [[Harbor Log]]"));
    assert!(out.contains("- [/] active child\n"));
    assert!(out.contains(":::lore:excerpt[ch-3]:::\n"));

    let task0 = tasks[0];
    // Task toggle is length-preserving; locate marker in output at same offset
    // adjusted by agenda delta.
    let delta = new_agenda.len() as isize - agenda.byte_range.len() as isize;
    let task0_out = (task0 as isize + delta) as usize;
    assert_eq!(&out[task0_out..task0_out + 3], "[-]");
    assert_eq!(
        &out[task0_out + 3..task0_out + 3 + " pending @due(2026-09-16) [[Harbor Log]]\n".len()],
        " pending @due(2026-09-16) [[Harbor Log]]\n"
    );
}

#[test]
fn descending_offset_avoids_index_drift() {
    // Two length-changing replaces: later core must be applied first so the
    // earlier offset still addresses the original span.
    let src = "\
:::alpha:one[short]:::\n\
:::beta:two[also-short]:::\n\
";
    let found = find_transclusions(src);
    assert_eq!(found.len(), 2);

    let long = ":::alpha:one[much-longer-options-here]:::";
    let longer = ":::beta:two[even-more-characters-than-before]:::";

    let out = apply_batch_mutations(
        src,
        &[
            // Intentionally list the earlier offset first; engine must still
            // apply descending so this does not corrupt the later span.
            Operation::ReplaceTransclusion {
                byte_offset: found[0].byte_range.start,
                new_block: long.into(),
            },
            Operation::ReplaceTransclusion {
                byte_offset: found[1].byte_range.start,
                new_block: longer.into(),
            },
        ],
    )
    .expect("descending batch");

    assert!(out.contains(long));
    assert!(out.contains(longer));
    assert!(!out.contains(":::alpha:one[short]:::"));
    assert!(!out.contains(":::beta:two[also-short]:::"));
    assert_eq!(parse(&out).to_source(), out);

    // Naive ascending apply would leave a stale later offset and fail to
    // replace beta — assert both cores match find_transclusions on the result.
    let after = find_transclusions(&out);
    assert_eq!(after.len(), 2);
    assert_eq!(after[0].core_text(), long);
    assert_eq!(after[1].core_text(), longer);
}

#[test]
fn atomic_write_success_matches_file() {
    let path = temp_note("ok.md");
    let _ = fs::remove_file(&path);

    write_atomic(&path, DOC.as_bytes()).expect("seed");
    let original = fs::read(&path).expect("read seed");

    let tasks = task_starts(DOC);
    let found = find_transclusions(DOC);
    let ops = [
        Operation::ToggleTask {
            byte_offset: tasks[0],
            target: TaskState::InProgress,
        },
        Operation::ReplaceTransclusion {
            byte_offset: found[1].byte_range.start,
            new_block: ":::lore:excerpt[ch-9]:::".into(),
        },
    ];

    let updated = apply_batch_mutations_to_path(DOC, &ops, &path).expect("write batch");
    let on_disk = fs::read(&path).expect("read result");
    assert_eq!(on_disk, updated.as_bytes());
    assert_ne!(on_disk, original);
    assert!(updated.contains("- [/] pending"));
    assert!(updated.contains(":::lore:excerpt[ch-9]:::"));

    let _ = fs::remove_file(&path);
}

#[test]
fn atomic_write_failure_leaves_original_intact() {
    let dir = temp_note("blocked-dir");
    fs::create_dir_all(&dir).expect("dir");
    // write_atomic to a path that is an existing directory fails; seed a note
    // beside it and attempt write to the directory path itself.
    let note = dir.with_extension("md");
    write_atomic(&note, DOC.as_bytes()).expect("seed note");
    let before = fs::read(&note).expect("before");

    let tasks = task_starts(DOC);
    let ops = [Operation::ToggleTask {
        byte_offset: tasks[0],
        target: TaskState::Completed,
    }];

    // Mutate in memory succeeds; writing onto an existing directory must fail
    // without touching the sibling note we care about preserving.
    let err = apply_batch_mutations_to_path(DOC, &ops, &dir).expect_err("dir write");
    assert!(matches!(err, BatchError::Io(_)));
    assert_eq!(fs::read(&note).expect("after"), before);

    let _ = fs::remove_file(&note);
    let _ = fs::remove_dir_all(&dir);
}

#[test]
fn crlf_and_trailing_whitespace_preserved() {
    let src = "Intro  \r\n:::logbook:agenda[2026-09-16]:::\r\n- [ ] task  \r\n";
    assert_eq!(parse(src).to_source(), src);

    let tasks = task_starts(src);
    let found = find_transclusions(src);
    let out = apply_batch_mutations(
        src,
        &[
            Operation::ToggleTask {
                byte_offset: tasks[0],
                target: TaskState::Blocked,
            },
            Operation::ReplaceTransclusion {
                byte_offset: found[0].byte_range.start,
                new_block: ":::logbook:agenda[today]:::".into(),
            },
        ],
    )
    .expect("crlf batch");

    assert!(out.contains("\r\n"));
    assert!(out.starts_with("Intro  \r\n"));
    assert!(out.ends_with("- [!] task  \r\n"));
    assert!(out.contains(":::logbook:agenda[today]:::\r\n"));
    assert_eq!(parse(&out).to_source(), out);
}

#[test]
fn overlapping_edits_error() {
    let tasks = task_starts(DOC);
    let err = apply_batch_mutations(
        DOC,
        &[
            Operation::ToggleTask {
                byte_offset: tasks[0],
                target: TaskState::Completed,
            },
            Operation::ToggleTask {
                byte_offset: tasks[0],
                target: TaskState::Blocked,
            },
        ],
    )
    .expect_err("overlap");
    assert!(matches!(err, BatchError::OverlappingEdits { .. }));
}

#[test]
fn empty_batch_is_identity() {
    let out = apply_batch_mutations(DOC, &[]).expect("empty");
    assert_eq!(out, DOC);
}

#[test]
fn not_a_task_surfaces_as_batch_error() {
    let err = apply_batch_mutations(
        DOC,
        &[Operation::ToggleTask {
            byte_offset: 0,
            target: TaskState::Completed,
        }],
    )
    .expect_err("not a task");
    assert!(matches!(err, BatchError::Task(_)));
}
