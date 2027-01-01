use std::path::Path;

use marlinspike_core::{
    propose_splice, ProposeSpliceError, ProposeSplicePayload, ProposeSpliceRequest, SplicePolicy,
    TaskState,
};
use serde_json::json;

#[test]
fn toggle_checklist_item_emits_dry_run_unified_patch_for_proposals_branch() {
    let source = "# Daily\n- [ ] Check halyard  \n- [ ] Log tide\r\n";
    let offset = source.find("[ ]").unwrap();

    let req: ProposeSpliceRequest = serde_json::from_value(json!({
        "target_branch": "proposals/logbook/2027-01-01",
        "note_path": "logbook/2027-01-01.md",
        "payload": {
            "kind": "toggle_checklist_item",
            "byte_offset": offset,
            "target_state": "completed"
        }
    }))
    .unwrap();

    let patch = propose_splice(&req, Some(source), &SplicePolicy::default()).unwrap();
    assert!(patch.dry_run);
    assert_eq!(patch.target_branch, "proposals/logbook/2027-01-01");
    assert_eq!(patch.note_path, "logbook/2027-01-01.md");
    assert_eq!(
        patch.proposed_content,
        "# Daily\n- [x] Check halyard  \n- [ ] Log tide\r\n"
    );
    assert!(patch.unified_diff.starts_with("--- a/logbook/2027-01-01.md\n+++ b/logbook/2027-01-01.md\n"));
    assert!(patch.unified_diff.contains("-- [ ] Check halyard  \n+- [x] Check halyard  \n"));
}

#[test]
fn patch_frontmatter_preserves_body_and_emits_unified_diff() {
    let source = "---\n$pkm:\n  status: draft\n$realm:\n  dock: north\n---\nKeep body  \n";
    let req = ProposeSpliceRequest {
        target_branch: "proposals/quartermaster/update-status".into(),
        note_path: "quartermaster/manifest.md".into(),
        payload: ProposeSplicePayload::PatchFrontmatter {
            patch: json!({
                "$pkm": { "status": "stocked" }
            }),
        },
    };

    let patch = propose_splice(&req, Some(source), &SplicePolicy::default()).unwrap();
    assert!(patch.dry_run);
    assert!(patch.proposed_content.contains("status: stocked"));
    assert!(patch.proposed_content.contains("dock: north"));
    assert!(patch.proposed_content.ends_with("Keep body  \n"));
    assert!(patch.unified_diff.contains("-  status: draft\n+  status: stocked\n"));
}

#[test]
fn append_maintenance_log_targets_section_and_preserves_following_sections() {
    let source = "# Vessel\r\n\r\n## Maintenance Log\r\n- Old entry\r\n\r\n## Crew\r\n- Bosun\r\n";
    let req = ProposeSpliceRequest {
        target_branch: "proposals/logbook/maint-1".into(),
        note_path: "logbook/vessel.md".into(),
        payload: ProposeSplicePayload::AppendMaintenanceLog {
            section_heading: Some("## Maintenance Log".into()),
            entry: "- New entry".into(),
        },
    };

    let patch = propose_splice(&req, Some(source), &SplicePolicy::default()).unwrap();
    assert!(patch.dry_run);
    assert_eq!(
        patch.proposed_content,
        "# Vessel\r\n\r\n## Maintenance Log\r\n- Old entry\r\n- New entry\r\n\r\n## Crew\r\n- Bosun\r\n"
    );
    assert!(patch.unified_diff.contains("+- New entry\n"));
}

#[test]
fn append_maintenance_log_at_eof_and_rejects_empty_or_missing_section() {
    let source = "# Notes\n- First";
    let eof_req = ProposeSpliceRequest {
        target_branch: "proposals/purser/eof".into(),
        note_path: "purser/ledger.md".into(),
        payload: ProposeSplicePayload::AppendMaintenanceLog {
            section_heading: None,
            entry: "- Second".into(),
        },
    };
    let patch = propose_splice(&eof_req, Some(source), &SplicePolicy::default()).unwrap();
    assert_eq!(patch.proposed_content, "# Notes\n- First\n- Second");

    let missing_section = ProposeSpliceRequest {
        target_branch: "proposals/purser/missing".into(),
        note_path: "purser/ledger.md".into(),
        payload: ProposeSplicePayload::AppendMaintenanceLog {
            section_heading: Some("## Nonexistent".into()),
            entry: "- Second".into(),
        },
    };
    assert!(matches!(
        propose_splice(&missing_section, Some(source), &SplicePolicy::default()),
        Err(ProposeSpliceError::SectionNotFound(_))
    ));

    let empty_entry = ProposeSpliceRequest {
        target_branch: "proposals/purser/empty".into(),
        note_path: "purser/ledger.md".into(),
        payload: ProposeSplicePayload::AppendMaintenanceLog {
            section_heading: None,
            entry: "   \n ".into(),
        },
    };
    assert!(matches!(
        propose_splice(&empty_entry, Some(source), &SplicePolicy::default()),
        Err(ProposeSpliceError::EmptyLogEntry)
    ));
}

#[test]
fn create_note_enforces_allowlisted_directories_and_non_existence() {
    let policy = SplicePolicy::with_allowlisted_dirs(["inbox/", "docent"]);
    let content = "---\n$pkm:\n  title: Rigging\n---\n\n# Rigging\n".to_string();

    let ok_req = ProposeSpliceRequest {
        target_branch: "proposals/docent/rigging".into(),
        note_path: "docent/rigging.md".into(),
        payload: ProposeSplicePayload::CreateNote {
            content: content.clone(),
        },
    };
    let patch = propose_splice(&ok_req, None, &policy).unwrap();
    assert!(patch.dry_run);
    assert!(patch
        .unified_diff
        .starts_with("--- /dev/null\n+++ b/docent/rigging.md\n@@ -0,0 +1,6 @@\n"));

    let denied_req = ProposeSpliceRequest {
        target_branch: "proposals/docent/escape".into(),
        note_path: "docent_other/rigging.md".into(),
        payload: ProposeSplicePayload::CreateNote {
            content: content.clone(),
        },
    };
    assert!(matches!(
        propose_splice(&denied_req, None, &policy),
        Err(ProposeSpliceError::DirectoryNotAllowlisted(_))
    ));

    assert!(matches!(
        propose_splice(&ok_req, Some("already here"), &policy),
        Err(ProposeSpliceError::NoteAlreadyExists(_))
    ));
}

#[test]
fn rejects_non_proposal_branches_and_unsafe_paths() {
    let policy = SplicePolicy::with_allowlisted_dirs(["inbox"]);
    let bad_branch = ProposeSpliceRequest {
        target_branch: "main".into(),
        note_path: "inbox/note.md".into(),
        payload: ProposeSplicePayload::CreateNote {
            content: "# Hi\n".into(),
        },
    };
    assert!(matches!(
        propose_splice(&bad_branch, None, &policy),
        Err(ProposeSpliceError::InvalidProposalBranch(_))
    ));

    let bad_path = ProposeSpliceRequest {
        target_branch: "proposals/docent/bad".into(),
        note_path: "../outside.md".into(),
        payload: ProposeSplicePayload::ToggleChecklistItem {
            byte_offset: 0,
            target_state: TaskState::Completed,
        },
    };
    assert!(matches!(
        propose_splice(&bad_path, Some("- [ ] x\n"), &policy),
        Err(ProposeSpliceError::InvalidNotePath(_))
    ));
}

#[test]
fn harbor_template_skills_meet_metadata_and_hygiene_invariants() {
    let repo_root = Path::new(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .unwrap()
        .parent()
        .unwrap();
    let roles = ["logbook", "quartermaster", "purser", "docent", "gavel"];
    let banned = [
        "Meridian",
        "Pennant",
        "Galley",
        "secretKey",
        "privateKey",
        "BEGIN PRIVATE",
        "\u{2014}",
        "\u{2013}",
    ];

    for role in roles {
        let skill_path = repo_root
            .join("crates")
            .join("harbor-template")
            .join(role)
            .join("SKILL.md");
        let text = std::fs::read_to_string(&skill_path)
            .unwrap_or_else(|e| panic!("failed to read {}: {e}", skill_path.display()));
        assert!(text.contains("author: Alan Woodyard <aewoodyard@gmail.com>"));
        assert!(text.contains("default_mode: read-only"));
        assert!(text.contains("taint_gate: true"));
        assert!(text.contains("target_branch_prefix: proposals/"));
        for word in banned {
            assert!(
                !text.contains(word),
                "{} contains banned token {:?}",
                skill_path.display(),
                word
            );
        }
    }
}
