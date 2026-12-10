//! Streaming SHA-256 and offline Ed25519 checks.
//!
//! File and byte hashes read 64 KiB at a time. A second read must report the
//! same byte count. Public keys are hex or SPKI PEM. Verification uses a
//! caller-supplied public key over caller-supplied payload bytes. Signing keys
//! stay outside this crate.
//!
//! Copyright (c) 2026 Alan Woodyard <aewoodyard@gmail.com>

pub mod ed25519;
pub mod sha256;
pub mod vectors;

pub use ed25519::{decode_hex, PublicKey, VerifyError};
pub use sha256::{hash_bytes, hash_file, hash_reader, Sha256Digest, Sha256Error, CHUNK_BYTES};
pub use vectors::{
    embedded, parse, verify, verify_embedded, CanonicalVectors, EdVector, ShaVector, VectorError,
    ATTRIBUTION, BANNED_TEXT, FIXTURE, SCHEMA,
};
