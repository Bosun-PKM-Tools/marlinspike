//! Streaming SHA-256 and a second read of the same bytes.
//!
//! Author: Alan Woodyard.

use std::io::{self, Read};

use sha2::{Digest, Sha256};

/// Bytes pulled on each hash update. This matches the canonical vector window.
pub const STREAM_CHUNK_BYTES: usize = 65536;

/// Lowercase SHA-256 hex and the number of bytes that produced it.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct StreamDigest {
    pub sha256_hex: String,
    pub byte_count: u64,
}

/// SHA-256 of an in-memory buffer, updated in 65536-byte windows.
pub fn sha256_hex(bytes: &[u8]) -> String {
    stream_sha256(std::io::Cursor::new(bytes))
        .expect("hashing memory")
        .sha256_hex
}

/// SHA-256 of every byte returned by `reader`, counted while hashing.
pub fn stream_sha256<R: Read>(mut reader: R) -> io::Result<StreamDigest> {
    let mut hasher = Sha256::new();
    let mut buf = vec![0u8; STREAM_CHUNK_BYTES];
    let mut byte_count = 0u64;
    loop {
        let read = reader.read(&mut buf)?;
        if read == 0 {
            break;
        }
        hasher.update(&buf[..read]);
        byte_count = byte_count.checked_add(read as u64).ok_or_else(|| {
            io::Error::new(
                io::ErrorKind::InvalidData,
                "byte count does not fit in u64",
            )
        })?;
    }
    Ok(StreamDigest {
        sha256_hex: format!("{:x}", hasher.finalize()),
        byte_count,
    })
}

/// Hash `bytes` after requiring `read_back` to be the same bytes.
///
/// A different length reports the two counts. Equal length with different
/// bytes is rejected before the digest is returned.
pub fn hash_bytes_with_read_back(bytes: &[u8], read_back: &[u8]) -> Result<StreamDigest, String> {
    if bytes.len() != read_back.len() {
        return Err(format!(
            "Hashed byte count {}. Read-back byte count {}.",
            bytes.len(),
            read_back.len()
        ));
    }
    if bytes != read_back {
        return Err("Read-back bytes do not match the hashed bytes.".to_string());
    }
    stream_sha256(std::io::Cursor::new(read_back))
        .map_err(|err| format!("Read-back hash failed: {err}"))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn known_digests_match_the_canonical_window() {
        assert_eq!(STREAM_CHUNK_BYTES, 65536);
        assert_eq!(
            sha256_hex(b""),
            "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        );
        assert_eq!(
            sha256_hex(b"abc"),
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        );
        let nist = b"abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq";
        assert_eq!(
            sha256_hex(nist),
            "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1"
        );
        let boundary = vec![0x61u8; 65537];
        let digest = hash_bytes_with_read_back(&boundary, &boundary).expect("read-back");
        assert_eq!(digest.byte_count, 65537);
        assert_eq!(
            digest.sha256_hex,
            "008ffc88d3c96a9f307524eb361e47c5222a887fc45fa0c1fb8d429c5c23b430"
        );
    }

    #[test]
    fn mismatched_read_back_is_rejected() {
        let err = hash_bytes_with_read_back(b"abc", b"abd").unwrap_err();
        assert!(err.contains("do not match"), "{err}");
        let err = hash_bytes_with_read_back(b"abc", b"ab").unwrap_err();
        assert!(err.contains("Read-back byte count"), "{err}");
    }
}
