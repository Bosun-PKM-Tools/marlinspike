//! Sovereign vault age envelopes: plaintext frontmatter, encrypted body.

use marlinspike_core::{
    decrypt_vault_note, decrypt_vault_payload, encrypt_vault_note, encrypt_vault_payload,
};

const SECRET_BODY: &str = "## Classified\nSECRET_PAYLOAD_NEVER_INLINE\nKeep hush.\n";

fn sample_note() -> String {
    format!(
        "---\n$pkm:\n  title: Sovereign Envelope\n$realm:\n  zone: dock\n---\n{SECRET_BODY}"
    )
}

#[test]
fn payload_round_trip_with_x25519_identity() {
    let identity = age::x25519::Identity::generate();
    let recipient = identity.to_public();
    let plaintext = b"vault-payload-bytes\n";

    let armored =
        encrypt_vault_payload(plaintext, &[&recipient]).expect("encrypt payload");
    assert!(
        armored.contains("BEGIN AGE ENCRYPTED FILE"),
        "expected ASCII armor, got {armored}"
    );
    assert!(
        !armored.contains("vault-payload-bytes"),
        "plaintext leaked into armor"
    );

    let recovered =
        decrypt_vault_payload(&armored, &[&identity]).expect("decrypt payload");
    assert_eq!(recovered, plaintext);
}

#[test]
fn note_envelope_keeps_frontmatter_plaintext_and_hides_body() {
    let identity = age::x25519::Identity::generate();
    let recipient = identity.to_public();
    let note = sample_note();

    let sealed = encrypt_vault_note(&note, &[&recipient]).expect("encrypt note");

    assert!(
        sealed.contains("$pkm:"),
        "frontmatter $pkm must remain plaintext for indexing"
    );
    assert!(
        sealed.contains("title: Sovereign Envelope"),
        "title key must remain readable"
    );
    assert!(
        sealed.contains("$realm:"),
        "dual-scope frontmatter must remain plaintext"
    );
    assert!(
        sealed.contains("```age"),
        "body must be wrapped in an age fence"
    );

    // Outside the ```age fence, raw body secrets must not appear.
    let fence_start = sealed
        .find("```age")
        .expect("age fence open");
    let before_fence = &sealed[..fence_start];
    assert!(
        !before_fence.contains("SECRET_PAYLOAD_NEVER_INLINE"),
        "secret leaked outside age fence: {before_fence}"
    );
    assert!(
        !before_fence.contains("Classified"),
        "body heading leaked outside age fence"
    );

    let opened = decrypt_vault_note(&sealed, &[&identity]).expect("decrypt note");
    assert_eq!(opened, note);
    assert!(
        opened.contains(SECRET_BODY.trim_end()),
        "decrypted body must restore original bytes"
    );
}

#[test]
fn decrypt_restores_exact_original_body_bytes() {
    let identity = age::x25519::Identity::generate();
    let recipient = identity.to_public();
    let body = "line-one\r\nline-two with unicode — café\n";
    let note = format!("---\n$pkm:\n  title: Bytes\n---\n{body}");

    let sealed = encrypt_vault_note(&note, &[&recipient]).expect("seal");
    let opened = decrypt_vault_note(&sealed, &[&identity]).expect("open");
    assert_eq!(opened.as_bytes(), note.as_bytes());
}
