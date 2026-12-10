//! Contract for the embedded canonical vector fixture.

use bosun_core::{
    hash_bytes, verify, verify_embedded, CanonicalVectors, PublicKey, VectorError, ATTRIBUTION,
    BANNED_TEXT, CHUNK_BYTES, FIXTURE, SCHEMA,
};

const SHA_LABELS: [&str; 4] = ["empty", "abc", "nist-448-bit", "chunk-boundary"];
const ED_LABELS: [&str; 3] = ["rfc8032-empty", "rfc8032-one-byte", "rfc8032-two-byte"];

fn load() -> CanonicalVectors {
    bosun_core::embedded().expect("canonical vectors")
}

#[test]
fn fixture_header_labels_and_chunk_boundary() {
    for word in BANNED_TEXT {
        assert!(!FIXTURE.contains(word), "{word}");
    }
    let vectors = load();
    assert_eq!(vectors.schema, SCHEMA);
    assert_eq!(vectors.attribution, ATTRIBUTION);
    assert!(vectors.attribution.contains("Alan Woodyard"));
    assert_eq!(CHUNK_BYTES, 65536);

    let sha_labels: Vec<&str> = vectors
        .sha256
        .iter()
        .map(|vector| vector.label.as_str())
        .collect();
    let ed_labels: Vec<&str> = vectors
        .ed25519
        .iter()
        .map(|vector| vector.label.as_str())
        .collect();
    assert_eq!(sha_labels, SHA_LABELS);
    assert_eq!(ed_labels, ED_LABELS);

    let boundary = vectors
        .sha256
        .iter()
        .find(|vector| vector.label == "chunk-boundary")
        .expect("chunk-boundary");
    assert_eq!(boundary.repeat_byte, Some(97));
    assert_eq!(boundary.times, Some(65537));
    assert_eq!(boundary.bytes, 65537);
    assert!(boundary.utf8.is_none());
    let digest = hash_bytes(&vec![97u8; 65537]).expect("boundary");
    assert_eq!(digest.bytes, 65537);
    assert_eq!(digest.updates, 2);
    assert_eq!(digest.hex, boundary.digest);
}

#[test]
fn embedded_fixture_verifies_sha256_and_ed25519() {
    verify_embedded().expect("embedded fixture");
    let vectors = load();
    for vector in &vectors.ed25519 {
        let from_hex = PublicKey::from_hex(&vector.public_key_hex).expect(&vector.label);
        let from_pem = PublicKey::from_spki_pem(&vector.public_key_pem).expect(&vector.label);
        assert_eq!(from_hex, from_pem, "{}", vector.label);
        assert_eq!(
            from_hex.to_spki_pem(),
            vector.public_key_pem,
            "{}",
            vector.label
        );
        let message = bosun_core::decode_hex(&vector.message_hex).expect(&vector.label);
        from_hex
            .verify_hex(&message, &vector.signature_hex)
            .unwrap_or_else(|err| panic!("{} signature: {err}", vector.label));
    }
}

#[test]
fn parser_rejects_banned_text_and_a_changed_digest() {
    let err = bosun_core::parse(r#"{"attribution":"Meridian"}"#).expect_err("banned");
    assert!(matches!(err, VectorError::BannedText { word: "Meridian" }));

    let mut vectors = load();
    vectors.sha256[0].digest = "0".repeat(64);
    let err = verify(&vectors).expect_err("digest");
    assert!(matches!(err, VectorError::Sha256 { .. }), "{err}");
}
