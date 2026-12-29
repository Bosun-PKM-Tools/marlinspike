//! Streaming SHA-256 and offline Ed25519 checks.
//!
//! File and byte hashes read 64 KiB at a time. A second read must report the
//! same byte count. Public keys are hex or SPKI PEM. Verification uses
//! `verify_strict` over caller-supplied payload bytes. A domain tag is framed
//! as `u8(len(tag)) || tag || 0x00 || payload`. Callers that must refuse the
//! RFC 8032 section 7.1 test key can call `reject_rfc8032_test_key`. Signing
//! keys stay outside this crate.
//!
//! Copyright (c) 2026 Alan Woodyard <aewoodyard@gmail.com>

pub mod ed25519;
pub mod sha256;
pub mod vectors;

pub use ed25519::{
    decode_hex, frame_domain_payload, PublicKey, VerifyError, RFC8032_TEST_PUBLIC_KEY_HEX,
};
pub use sha256::{hash_bytes, hash_file, hash_reader, Sha256Digest, Sha256Error, CHUNK_BYTES};
pub use vectors::{
    embedded, parse, verify, verify_embedded, CanonicalVectors, EdVector, ShaVector, VectorError,
    ATTRIBUTION, BANNED_TEXT, FIXTURE, SCHEMA,
};
