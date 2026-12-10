//! Offline contract for the shared canonical vector fixture.
//!
//! A note with a leading UTF-8 BOM, a YAML frontmatter comment, and body bytes
//! must round-trip through `Parse::to_source`. The same note bytes expose the
//! comment and the body as CST nodes. The fixture check accepts the streaming
//! SHA-256 cases and the RFC 8032 public-key records.

use ed25519_dalek::{Signature, Verifier, VerifyingKey};
use marlinspike_core::{parse, SyntaxKind};
use serde::Deserialize;
use sha2::{Digest, Sha256};

const FIXTURE: &str = include_str!("../../../fixtures/canonical-vectors.json");
const SCHEMA: &str = "marlinspike.canonical-vectors.v1";
const ATTRIBUTION: &str = "Copyright (c) 2026 Alan Woodyard <aewoodyard@gmail.com>";
const SHA_CHUNK: usize = 65536;
const SHA_LABELS: [&str; 4] = ["empty", "abc", "nist-448-bit", "chunk-boundary"];
const ED_LABELS: [&str; 3] = ["rfc8032-empty", "rfc8032-one-byte", "rfc8032-two-byte"];

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
struct CanonicalVectors {
    attribution: String,
    schema: String,
    sha256: Vec<ShaVector>,
    ed25519: Vec<EdVector>,
}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
struct ShaVector {
    label: String,
    #[serde(default)]
    utf8: Option<String>,
    #[serde(rename = "repeatByte", default)]
    repeat_byte: Option<u8>,
    #[serde(default)]
    times: Option<usize>,
    digest: String,
    bytes: u64,
}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
struct EdVector {
    label: String,
    #[serde(rename = "publicKeyHex")]
    public_key_hex: String,
    #[serde(rename = "publicKeyPem")]
    public_key_pem: String,
    #[serde(rename = "signatureHex")]
    signature_hex: String,
    #[serde(rename = "messageHex")]
    message_hex: String,
    #[serde(rename = "messageUtf8", default)]
    message_utf8: Option<String>,
}

fn sample_note() -> String {
    [
        "---",
        "$pkm:",
        "  # yard comment stays on this line",
        "  title: Vector Note",
        "---",
        "Body line stays.  ",
        "- [ ] untouched task",
        "",
    ]
    .join("\n")
}

fn streaming_sha256(bytes: &[u8]) -> (String, usize) {
    let mut hasher = Sha256::new();
    let mut updates = 0;
    for chunk in bytes.chunks(SHA_CHUNK) {
        hasher.update(chunk);
        updates += 1;
    }
    (format!("{:x}", hasher.finalize()), updates)
}

fn hex_val(byte: u8) -> Option<u8> {
    match byte {
        b'0'..=b'9' => Some(byte - b'0'),
        b'a'..=b'f' => Some(byte - b'a' + 10),
        _ => None,
    }
}

fn decode_hex(label: &str, text: &str) -> Vec<u8> {
    assert!(text.len() % 2 == 0, "{label} hex length");
    let raw = text.as_bytes();
    let mut out = Vec::with_capacity(text.len() / 2);
    for pair in raw.chunks(2) {
        let hi = hex_val(pair[0]).unwrap_or_else(|| panic!("{label} hex digit"));
        let lo = hex_val(pair[1]).unwrap_or_else(|| panic!("{label} hex digit"));
        out.push((hi << 4) | lo);
    }
    out
}

fn base64_encode(data: &[u8]) -> String {
    const TABLE: &[u8] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    let mut out = String::new();
    let mut index = 0;
    while index + 3 <= data.len() {
        let packed =
            ((data[index] as u32) << 16) | ((data[index + 1] as u32) << 8) | data[index + 2] as u32;
        out.push(TABLE[((packed >> 18) & 63) as usize] as char);
        out.push(TABLE[((packed >> 12) & 63) as usize] as char);
        out.push(TABLE[((packed >> 6) & 63) as usize] as char);
        out.push(TABLE[(packed & 63) as usize] as char);
        index += 3;
    }
    let rest = data.len() - index;
    if rest == 1 {
        let packed = (data[index] as u32) << 16;
        out.push(TABLE[((packed >> 18) & 63) as usize] as char);
        out.push(TABLE[((packed >> 12) & 63) as usize] as char);
        out.push('=');
        out.push('=');
    } else if rest == 2 {
        let packed = ((data[index] as u32) << 16) | ((data[index + 1] as u32) << 8);
        out.push(TABLE[((packed >> 18) & 63) as usize] as char);
        out.push(TABLE[((packed >> 12) & 63) as usize] as char);
        out.push(TABLE[((packed >> 6) & 63) as usize] as char);
        out.push('=');
    }
    out
}

fn public_key_pem(raw: &[u8]) -> String {
    assert_eq!(raw.len(), 32);
    let mut der = Vec::with_capacity(44);
    der.extend_from_slice(&[
        0x30, 0x2a, 0x30, 0x05, 0x06, 0x03, 0x2b, 0x65, 0x70, 0x03, 0x21, 0x00,
    ]);
    der.extend_from_slice(raw);
    format!(
        "-----BEGIN PUBLIC KEY-----\n{}\n-----END PUBLIC KEY-----\n",
        base64_encode(&der)
    )
}

fn sha_material(vector: &ShaVector) -> Vec<u8> {
    match (&vector.utf8, vector.repeat_byte, vector.times) {
        (Some(text), None, None) => text.as_bytes().to_vec(),
        (None, Some(byte), Some(times)) => vec![byte; times],
        _ => panic!(
            "{} must set utf8, or repeatByte together with times",
            vector.label
        ),
    }
}

fn load_vectors() -> CanonicalVectors {
    for banned in [
        "Meridian",
        "Pennant",
        "secretKey",
        "privateKey",
        "BEGIN PRIVATE",
    ] {
        assert!(
            !FIXTURE.contains(banned),
            "fixture must not contain {banned}"
        );
    }
    serde_json::from_str(FIXTURE).expect("canonical vector schema")
}

#[test]
fn rowan_cst_preserves_bom_frontmatter_comment_and_body() {
    let note = sample_note();
    let comment = "  # yard comment stays on this line\n";
    let body = "Body line stays.  \n- [ ] untouched task\n";
    assert!(note.contains(comment));
    assert!(note.ends_with(body));

    let parsed = parse(&note);
    assert!(
        parsed.errors.is_empty(),
        "frontmatter note should parse cleanly: {:?}",
        parsed.errors
    );
    assert_eq!(parsed.to_source(), note);
    assert!(
        parsed.syntax().descendants().any(
            |node| node.kind() == SyntaxKind::YamlComment && node.text().to_string() == comment
        ),
        "YAML frontmatter comment must survive as its own CST node"
    );
    let body_node = parsed
        .syntax()
        .descendants()
        .find(|node| node.kind() == SyntaxKind::Body)
        .expect("body node");
    assert_eq!(body_node.text().to_string(), body);

    let src = format!("\u{FEFF}{note}");
    assert_eq!(&src.as_bytes()[..3], &[0xEF, 0xBB, 0xBF]);
    let round_trip = parse(&src).to_source();
    assert_eq!(round_trip, src);
    assert_eq!(&round_trip.as_bytes()[..3], &[0xEF, 0xBB, 0xBF]);
    assert!(round_trip.contains(comment));
    assert!(round_trip.ends_with(body));
    assert_eq!(&round_trip[3..], note);
}

#[test]
fn canonical_vectors_match_streaming_sha256_and_ed25519() {
    let fixture = load_vectors();
    assert_eq!(fixture.attribution, ATTRIBUTION);
    assert!(fixture.attribution.contains("Alan Woodyard"));
    assert_eq!(fixture.schema, SCHEMA);
    assert_eq!(fixture.sha256.len(), SHA_LABELS.len());
    assert_eq!(fixture.ed25519.len(), ED_LABELS.len());

    for (vector, expected_label) in fixture.sha256.iter().zip(SHA_LABELS) {
        assert_eq!(vector.label, expected_label);
        assert_eq!(vector.digest.len(), 64, "{}", vector.label);
        assert!(
            vector
                .digest
                .bytes()
                .all(|byte| byte.is_ascii_hexdigit() && !byte.is_ascii_uppercase()),
            "{} digest must be lowercase hex",
            vector.label
        );
        let material = sha_material(vector);
        assert_eq!(material.len() as u64, vector.bytes, "{}", vector.label);
        let (digest, updates) = streaming_sha256(&material);
        assert_eq!(digest, vector.digest, "{}", vector.label);
        let expected_updates = material.len().div_ceil(SHA_CHUNK);
        assert_eq!(updates, expected_updates, "{}", vector.label);
    }

    let boundary = fixture
        .sha256
        .iter()
        .find(|vector| vector.label == "chunk-boundary")
        .expect("chunk-boundary");
    assert_eq!(boundary.repeat_byte, Some(97));
    assert_eq!(boundary.times, Some(65537));
    assert_eq!(boundary.bytes, 65537);
    assert!(boundary.utf8.is_none());

    for (vector, expected_label) in fixture.ed25519.iter().zip(ED_LABELS) {
        assert_eq!(vector.label, expected_label);
        let public_key = decode_hex(&vector.label, &vector.public_key_hex);
        let signature = decode_hex(&vector.label, &vector.signature_hex);
        let message = decode_hex(&vector.label, &vector.message_hex);
        assert_eq!(public_key.len(), 32, "{}", vector.label);
        assert_eq!(signature.len(), 64, "{}", vector.label);
        assert_eq!(
            vector.public_key_pem,
            public_key_pem(&public_key),
            "{}",
            vector.label
        );
        match std::str::from_utf8(&message) {
            Ok(text) => assert_eq!(
                vector.message_utf8.as_deref(),
                Some(text),
                "{}",
                vector.label
            ),
            Err(_) => assert!(vector.message_utf8.is_none(), "{}", vector.label),
        }

        let key_bytes: [u8; 32] = public_key.as_slice().try_into().expect("32-byte key");
        let key = VerifyingKey::from_bytes(&key_bytes).expect(&vector.label);
        let sig = Signature::from_slice(&signature).expect(&vector.label);
        key.verify(&message, &sig)
            .unwrap_or_else(|err| panic!("{} signature: {err}", vector.label));

        let mut tampered = signature.clone();
        let last = tampered.len() - 1;
        tampered[last] ^= 0x01;
        let bad = Signature::from_slice(&tampered).expect("tampered signature bytes");
        assert!(
            key.verify(&message, &bad).is_err(),
            "{} must reject a changed signature",
            vector.label
        );
    }
}
