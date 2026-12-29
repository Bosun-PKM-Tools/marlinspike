//! Embedded `marlinspike.canonical-vectors.v1` fixture.
//!
//! The JSON file is `fixtures/canonical-vectors.json`. The attribution line
//! names Alan Woodyard.

use serde::Deserialize;
use thiserror::Error;

use crate::ed25519::{decode_hex, PublicKey, VerifyError};
use crate::sha256::{hash_bytes, Sha256Error, CHUNK_BYTES};

/// Schema name stored in the fixture file.
pub const SCHEMA: &str = "marlinspike.canonical-vectors.v1";

/// Copyright line required in the fixture file.
pub const ATTRIBUTION: &str = "Copyright (c) 2026 Alan Woodyard <aewoodyard@gmail.com>";

/// Text that must not appear in the fixture file.
pub const BANNED_TEXT: &[&str] = &[
    "Meridian",
    "Pennant",
    "secretKey",
    "privateKey",
    "BEGIN PRIVATE",
];

/// Raw fixture JSON, embedded from `fixtures/canonical-vectors.json`.
pub const FIXTURE: &str = include_str!("../../../fixtures/canonical-vectors.json");

/// Parsed canonical vector file.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct CanonicalVectors {
    pub attribution: String,
    pub schema: String,
    pub sha256: Vec<ShaVector>,
    pub ed25519: Vec<EdVector>,
}

/// One SHA-256 vector.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ShaVector {
    pub label: String,
    #[serde(default)]
    pub utf8: Option<String>,
    #[serde(rename = "repeatByte", default)]
    pub repeat_byte: Option<u8>,
    #[serde(default)]
    pub times: Option<usize>,
    pub digest: String,
    pub bytes: u64,
}

/// One Ed25519 public verification record.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct EdVector {
    pub label: String,
    #[serde(rename = "publicKeyHex")]
    pub public_key_hex: String,
    #[serde(rename = "publicKeyPem")]
    pub public_key_pem: String,
    #[serde(rename = "signatureHex")]
    pub signature_hex: String,
    #[serde(rename = "messageHex")]
    pub message_hex: String,
    #[serde(rename = "messageUtf8", default)]
    pub message_utf8: Option<String>,
}

/// Failure while reading or checking the fixture.
#[derive(Debug, Error)]
pub enum VectorError {
    #[error("canonical vectors contain banned text {word}")]
    BannedText { word: &'static str },
    #[error("canonical vectors failed to parse: {0}")]
    Json(#[from] serde_json::Error),
    #[error("canonical vector schema is {found}, expected {expected}")]
    Schema {
        found: String,
        expected: &'static str,
    },
    #[error("canonical vector attribution must name Alan Woodyard")]
    Attribution,
    #[error("sha256 vector {label}: {reason}")]
    Sha256 { label: String, reason: String },
    #[error("ed25519 vector {label}: {reason}")]
    Ed25519 { label: String, reason: String },
}

/// Parse fixture JSON, reject banned text, and require the schema and attribution.
pub fn parse(json: &str) -> Result<CanonicalVectors, VectorError> {
    if let Some(word) = banned_word(json) {
        return Err(VectorError::BannedText { word });
    }
    let vectors: CanonicalVectors = serde_json::from_str(json)?;
    check_header(&vectors)?;
    Ok(vectors)
}

/// Load the embedded fixture.
pub fn embedded() -> Result<CanonicalVectors, VectorError> {
    parse(FIXTURE)
}

/// Check SHA-256 digests and Ed25519 signatures in `vectors`.
pub fn verify(vectors: &CanonicalVectors) -> Result<(), VectorError> {
    check_header(vectors)?;
    for vector in &vectors.sha256 {
        verify_sha(vector)?;
    }
    for vector in &vectors.ed25519 {
        verify_ed25519(vector)?;
    }
    Ok(())
}

/// Load the embedded fixture and check every vector.
pub fn verify_embedded() -> Result<(), VectorError> {
    verify(&embedded()?)
}

fn check_header(vectors: &CanonicalVectors) -> Result<(), VectorError> {
    if let Some(word) = banned_word(&vectors.attribution) {
        return Err(VectorError::BannedText { word });
    }
    if let Some(word) = banned_word(&vectors.schema) {
        return Err(VectorError::BannedText { word });
    }
    if vectors.schema != SCHEMA {
        return Err(VectorError::Schema {
            found: vectors.schema.clone(),
            expected: SCHEMA,
        });
    }
    if vectors.attribution != ATTRIBUTION || !vectors.attribution.contains("Alan Woodyard") {
        return Err(VectorError::Attribution);
    }
    Ok(())
}

fn verify_sha(vector: &ShaVector) -> Result<(), VectorError> {
    if let Some(word) = banned_word(&vector.label) {
        return Err(VectorError::BannedText { word });
    }
    if vector.digest.len() != 64
        || !vector
            .digest
            .bytes()
            .all(|byte| matches!(byte, b'0'..=b'9' | b'a'..=b'f'))
    {
        return Err(sha_err(
            &vector.label,
            "digest must be 64 lowercase hex characters",
        ));
    }
    let material = sha_material(vector)?;
    if material.len() as u64 != vector.bytes {
        return Err(sha_err(
            &vector.label,
            format!(
                "declared byte count is {}, material length is {}",
                vector.bytes,
                material.len()
            ),
        ));
    }
    let digest = hash_bytes(&material).map_err(|err| sha_from_hash(&vector.label, err))?;
    if digest.bytes != vector.bytes {
        return Err(sha_err(
            &vector.label,
            format!(
                "hashed {} bytes, fixture declares {}",
                digest.bytes, vector.bytes
            ),
        ));
    }
    if digest.hex != vector.digest {
        return Err(sha_err(
            &vector.label,
            format!(
                "digest mismatch: computed {}, fixture {}",
                digest.hex, vector.digest
            ),
        ));
    }
    let expected_updates = material.len().div_ceil(CHUNK_BYTES);
    if digest.updates != expected_updates {
        return Err(sha_err(
            &vector.label,
            format!(
                "stream updates were {}, expected {expected_updates}",
                digest.updates
            ),
        ));
    }
    Ok(())
}

fn verify_ed25519(vector: &EdVector) -> Result<(), VectorError> {
    for text in [
        vector.label.as_str(),
        vector.public_key_hex.as_str(),
        vector.public_key_pem.as_str(),
        vector.signature_hex.as_str(),
        vector.message_hex.as_str(),
    ] {
        if let Some(word) = banned_word(text) {
            return Err(VectorError::BannedText { word });
        }
    }
    let key = PublicKey::from_hex(&vector.public_key_hex).map_err(|err| ed_err(vector, err))?;
    let from_pem =
        PublicKey::from_spki_pem(&vector.public_key_pem).map_err(|err| ed_err(vector, err))?;
    if from_pem != key {
        return Err(ed_reason(
            vector,
            "public key hex and SPKI PEM name different keys",
        ));
    }
    if key.to_spki_pem() != vector.public_key_pem {
        return Err(ed_reason(
            vector,
            "SPKI PEM text does not match the public key hex",
        ));
    }
    let message = decode_hex(&vector.message_hex).map_err(|err| ed_err(vector, err))?;
    match std::str::from_utf8(&message) {
        Ok(text) => {
            if vector.message_utf8.as_deref() != Some(text) {
                return Err(ed_reason(vector, "messageUtf8 does not match messageHex"));
            }
        }
        Err(_) => {
            if vector.message_utf8.is_some() {
                return Err(ed_reason(
                    vector,
                    "messageUtf8 is set for non-UTF-8 message bytes",
                ));
            }
        }
    }
    let signature = decode_hex(&vector.signature_hex).map_err(|err| ed_err(vector, err))?;
    key.verify(&message, &signature)
        .map_err(|err| ed_err(vector, err))?;
    if key.is_rfc8032_test_key() {
        match key.verify_rejecting_rfc8032_test_key(&message, &signature) {
            Err(VerifyError::Rfc8032TestKey) => {}
            Ok(()) => {
                return Err(ed_reason(
                    vector,
                    "RFC 8032 test key was accepted by the reject guard",
                ));
            }
            Err(err) => return Err(ed_err(vector, err)),
        }
    }
    let mut tampered = signature;
    let last = tampered.len() - 1;
    tampered[last] ^= 0x01;
    match key.verify(&message, &tampered) {
        Err(VerifyError::SignatureRejected) => Ok(()),
        Ok(()) => Err(ed_reason(vector, "changed signature was accepted")),
        Err(err) => Err(ed_err(vector, err)),
    }
}

fn sha_material(vector: &ShaVector) -> Result<Vec<u8>, VectorError> {
    match (&vector.utf8, vector.repeat_byte, vector.times) {
        (Some(text), None, None) => Ok(text.as_bytes().to_vec()),
        (None, Some(byte), Some(times)) => Ok(vec![byte; times]),
        _ => Err(sha_err(
            &vector.label,
            "vector must set utf8, or repeatByte together with times",
        )),
    }
}

fn banned_word(text: &str) -> Option<&'static str> {
    BANNED_TEXT.iter().copied().find(|word| text.contains(word))
}

fn sha_err(label: &str, reason: impl Into<String>) -> VectorError {
    VectorError::Sha256 {
        label: label.to_string(),
        reason: reason.into(),
    }
}

fn sha_from_hash(label: &str, err: Sha256Error) -> VectorError {
    sha_err(label, err.to_string())
}

fn ed_reason(vector: &EdVector, reason: impl Into<String>) -> VectorError {
    VectorError::Ed25519 {
        label: vector.label.clone(),
        reason: reason.into(),
    }
}

fn ed_err(vector: &EdVector, err: VerifyError) -> VectorError {
    ed_reason(vector, err.to_string())
}
