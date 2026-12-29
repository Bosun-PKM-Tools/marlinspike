//! Streaming SHA-256 with a second-pass byte count.
//!
//! Each pass reads 64 KiB windows. The second pass must report the same number
//! of bytes as the hashed pass. A different count is `Sha256Error::ByteCountMismatch`.

use std::fs::File;
use std::io::{self, Cursor, Read, Seek, SeekFrom};
use std::path::Path;

use sha2::{Digest, Sha256};
use thiserror::Error;

/// Window size for both the hash pass and the read-back pass.
pub const CHUNK_BYTES: usize = 64 * 1024;

/// Lowercase SHA-256 hex, the hashed length, and the number of 64 KiB windows.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Sha256Digest {
    pub hex: String,
    pub bytes: u64,
    pub updates: usize,
}

/// Failure while hashing or while checking the second read.
#[derive(Debug, Error)]
pub enum Sha256Error {
    #[error("sha256 read failed: {0}")]
    Io(#[from] io::Error),
    #[error("path is not a file")]
    NotAFile,
    /// The hashed length and the second read disagree.
    #[error("sha256 byte count mismatch: hashed {hashed} bytes, read back {read_back} bytes")]
    ByteCountMismatch { hashed: u64, read_back: u64 },
}

/// Hash `bytes` in 64 KiB windows, then read those bytes again.
pub fn hash_bytes(bytes: &[u8]) -> Result<Sha256Digest, Sha256Error> {
    hash_reader(&mut Cursor::new(bytes))
}

/// Hash a seekable reader, rewind, and require the second read to match the hashed length.
pub fn hash_reader<R: Read + Seek>(reader: &mut R) -> Result<Sha256Digest, Sha256Error> {
    reader.seek(SeekFrom::Start(0))?;
    let (hex, bytes, updates) = hash_pass(reader)?;
    reader.seek(SeekFrom::Start(0))?;
    let read_back = count_pass(reader)?;
    if read_back != bytes {
        return Err(Sha256Error::ByteCountMismatch {
            hashed: bytes,
            read_back,
        });
    }
    Ok(Sha256Digest {
        hex,
        bytes,
        updates,
    })
}

/// Hash a file, open it again, and require the second read to match the hashed length.
pub fn hash_file(path: &Path) -> Result<Sha256Digest, Sha256Error> {
    let mut first = open_file(path)?;
    let (hex, bytes, updates) = hash_pass(&mut first)?;
    let mut second = open_file(path)?;
    let read_back = count_pass(&mut second)?;
    if read_back != bytes {
        return Err(Sha256Error::ByteCountMismatch {
            hashed: bytes,
            read_back,
        });
    }
    Ok(Sha256Digest {
        hex,
        bytes,
        updates,
    })
}

fn open_file(path: &Path) -> Result<File, Sha256Error> {
    let file = File::open(path)?;
    if !file.metadata()?.is_file() {
        return Err(Sha256Error::NotAFile);
    }
    Ok(file)
}

fn hash_pass<R: Read>(reader: &mut R) -> Result<(String, u64, usize), Sha256Error> {
    let mut hasher = Sha256::new();
    let mut window = [0u8; CHUNK_BYTES];
    let mut total = 0u64;
    let mut updates = 0usize;
    loop {
        let read = read_window(reader, &mut window)?;
        if read == 0 {
            break;
        }
        hasher.update(&window[..read]);
        total += read as u64;
        updates += 1;
    }
    Ok((format!("{:x}", hasher.finalize()), total, updates))
}

fn count_pass<R: Read>(reader: &mut R) -> Result<u64, Sha256Error> {
    let mut window = [0u8; CHUNK_BYTES];
    let mut total = 0u64;
    loop {
        let read = read_window(reader, &mut window)?;
        if read == 0 {
            break;
        }
        total += read as u64;
    }
    Ok(total)
}

/// Fill one 64 KiB window. Short reads are coalesced. A zero read ends the pass.
fn read_window<R: Read>(reader: &mut R, window: &mut [u8]) -> Result<usize, Sha256Error> {
    let mut filled = 0usize;
    while filled < window.len() {
        match reader.read(&mut window[filled..]) {
            Ok(0) => break,
            Ok(count) => filled += count,
            Err(err) if err.kind() == io::ErrorKind::Interrupted => continue,
            Err(err) => return Err(err.into()),
        }
    }
    Ok(filled)
}

#[cfg(test)]
mod tests {
    use super::*;

    struct SplitPass {
        first: usize,
        second: usize,
        pos: usize,
        pass: u8,
        seeks: u8,
    }

    impl SplitPass {
        fn new(first: usize, second: usize) -> Self {
            Self {
                first,
                second,
                pos: 0,
                pass: 0,
                seeks: 0,
            }
        }

        fn limit(&self) -> usize {
            if self.pass == 0 {
                self.first
            } else {
                self.second
            }
        }
    }

    impl Read for SplitPass {
        fn read(&mut self, buf: &mut [u8]) -> io::Result<usize> {
            if buf.is_empty() || self.pos >= self.limit() {
                return Ok(0);
            }
            buf[0] = b'a';
            self.pos += 1;
            Ok(1)
        }
    }

    impl Seek for SplitPass {
        fn seek(&mut self, pos: SeekFrom) -> io::Result<u64> {
            match pos {
                SeekFrom::Start(0) => {
                    if self.seeks > 0 {
                        self.pass = self.pass.saturating_add(1);
                    }
                    self.seeks = self.seeks.saturating_add(1);
                    self.pos = 0;
                    Ok(0)
                }
                _ => Err(io::Error::new(
                    io::ErrorKind::InvalidInput,
                    "only rewind to the start",
                )),
            }
        }
    }

    #[test]
    fn chunk_size_is_64_kib() {
        assert_eq!(CHUNK_BYTES, 65536);
    }

    #[test]
    fn empty_and_abc_match_known_digests() {
        let empty = hash_bytes(b"").expect("empty");
        assert_eq!(empty.bytes, 0);
        assert_eq!(empty.updates, 0);
        assert_eq!(
            empty.hex,
            "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        );

        let abc = hash_bytes(b"abc").expect("abc");
        assert_eq!(abc.bytes, 3);
        assert_eq!(abc.updates, 1);
        assert_eq!(
            abc.hex,
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        );
    }

    #[test]
    fn chunk_boundaries_hash_cleanly() {
        let empty = hash_bytes(b"").expect("empty");
        assert_eq!(empty.bytes, 0);
        assert_eq!(empty.updates, 0);

        let under = hash_bytes(&vec![0x61; CHUNK_BYTES - 1]).expect("65535");
        assert_eq!(under.bytes, (CHUNK_BYTES as u64) - 1);
        assert_eq!(under.updates, 1);

        let exact = hash_bytes(&vec![0x61; CHUNK_BYTES]).expect("65536");
        assert_eq!(exact.bytes, CHUNK_BYTES as u64);
        assert_eq!(exact.updates, 1);

        let over = hash_bytes(&vec![0x61; CHUNK_BYTES + 1]).expect("65537");
        assert_eq!(over.bytes, (CHUNK_BYTES as u64) + 1);
        assert_eq!(over.updates, 2);
    }

    #[test]
    fn exact_window_is_one_update_and_one_extra_byte_is_two() {
        let exact = vec![0u8; CHUNK_BYTES];
        let one = hash_bytes(&exact).expect("exact");
        assert_eq!(one.bytes, CHUNK_BYTES as u64);
        assert_eq!(one.updates, 1);

        let mut extra = exact;
        extra.push(0);
        let two = hash_bytes(&extra).expect("extra");
        assert_eq!(two.bytes, (CHUNK_BYTES as u64) + 1);
        assert_eq!(two.updates, 2);
    }

    fn assert_mismatch(first: usize, second: usize) {
        let err = hash_reader(&mut SplitPass::new(first, second)).expect_err("mismatch");
        match err {
            Sha256Error::ByteCountMismatch { hashed, read_back } => {
                assert_eq!(hashed, first as u64);
                assert_eq!(read_back, second as u64);
            }
            other => panic!("expected byte count mismatch, got {other:?}"),
        }
    }

    #[test]
    fn second_pass_short_read_is_a_byte_count_mismatch() {
        assert_mismatch(65537, 65536);
        assert_mismatch(65536, 65535);
        assert_mismatch(1, 0);
    }

    #[test]
    fn second_pass_long_read_is_a_byte_count_mismatch() {
        assert_mismatch(65536, 65537);
        assert_mismatch(65535, 65536);
        assert_mismatch(0, 1);
    }

    #[test]
    fn file_read_back_matches_bytes() {
        let path =
            std::env::temp_dir().join(format!("bosun-core-sha256-{}.bin", std::process::id()));
        std::fs::write(&path, b"abc").expect("write");
        let digest = hash_file(&path);
        let _ = std::fs::remove_file(&path);
        assert_eq!(digest.expect("file"), hash_bytes(b"abc").expect("bytes"));
    }

    #[test]
    fn directory_is_rejected() {
        let err = hash_file(&std::env::temp_dir()).expect_err("directory");
        assert!(
            matches!(err, Sha256Error::NotAFile | Sha256Error::Io(_)),
            "{err:?}"
        );
    }
}
