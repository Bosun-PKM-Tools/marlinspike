//! Contract for the embedded canonical vector fixture.

use std::io::{self, Cursor, Read, Seek, SeekFrom};

use bosun_core::{
    frame_domain_payload, hash_bytes, hash_reader, verify, verify_embedded, CanonicalVectors,
    PublicKey, Sha256Error, VectorError, VerifyError, ATTRIBUTION, BANNED_TEXT, CHUNK_BYTES,
    FIXTURE, RFC8032_TEST_PUBLIC_KEY_HEX, SCHEMA,
};

const SHA_LABELS: [&str; 4] = ["empty", "abc", "nist-448-bit", "chunk-boundary"];
const ED_LABELS: [&str; 3] = ["rfc8032-empty", "rfc8032-one-byte", "rfc8032-two-byte"];
const RFC8032_EMPTY_SIGNATURE: &str = "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b";
const RFC8032_ONE_BYTE_PUBLIC: &str =
    "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c";
const RFC8032_ONE_BYTE_SIGNATURE: &str = "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00";

fn load() -> CanonicalVectors {
    bosun_core::embedded().expect("canonical vectors")
}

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

fn add_group_order(signature: &mut [u8]) {
    const ORDER: [u8; 32] = [
        0xed, 0xd3, 0xf5, 0x5c, 0x1a, 0x63, 0x12, 0x58, 0xd6, 0x9c, 0xf7, 0xa2, 0xde, 0xf9, 0xde,
        0x14, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        0x00, 0x10,
    ];
    let mut carry = 0u16;
    for index in 0..32 {
        let sum = signature[32 + index] as u16 + ORDER[index] as u16 + carry;
        signature[32 + index] = sum as u8;
        carry = sum >> 8;
    }
    assert_eq!(carry, 0);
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

#[test]
fn sha256_chunk_boundaries_and_read_back_mismatches() {
    let empty = hash_bytes(b"").expect("empty");
    assert_eq!(empty.bytes, 0);
    assert_eq!(empty.updates, 0);

    let under = hash_bytes(&vec![0x61; CHUNK_BYTES - 1]).expect("65535");
    assert_eq!(under.bytes, 65535);
    assert_eq!(under.updates, 1);

    let exact = hash_bytes(&vec![0x61; CHUNK_BYTES]).expect("65536");
    assert_eq!(exact.bytes, 65536);
    assert_eq!(exact.updates, 1);

    let over = hash_bytes(&vec![0x61; CHUNK_BYTES + 1]).expect("65537");
    assert_eq!(over.bytes, 65537);
    assert_eq!(over.updates, 2);

    let matched = hash_reader(&mut Cursor::new(vec![0x61; CHUNK_BYTES])).expect("cursor");
    assert_eq!(matched.bytes, 65536);

    assert_mismatch(65537, 65536);
    assert_mismatch(65536, 65537);
    assert_mismatch(0, 1);
    assert_mismatch(1, 0);
}

#[test]
fn ed25519_rejects_malleable_signatures_and_invalid_keys() {
    let key = PublicKey::from_hex(RFC8032_TEST_PUBLIC_KEY_HEX).expect("rfc8032");
    let mut malleable = bosun_core::decode_hex(RFC8032_EMPTY_SIGNATURE).expect("sig");
    add_group_order(&mut malleable);
    assert_eq!(
        key.verify(b"", &malleable),
        Err(VerifyError::SignatureRejected)
    );

    let mut corrupted = bosun_core::decode_hex(RFC8032_EMPTY_SIGNATURE).expect("sig");
    corrupted[10] ^= 0x01;
    assert_eq!(
        key.verify(b"", &corrupted),
        Err(VerifyError::SignatureRejected)
    );

    assert_eq!(
        PublicKey::from_hex("abc"),
        Err(VerifyError::OddHex { len: 3 })
    );
    assert_eq!(PublicKey::from_hex("zz"), Err(VerifyError::BadHexDigit));
    assert_eq!(
        PublicKey::from_hex("aa"),
        Err(VerifyError::PublicKeyLength { got: 1 })
    );
    assert_eq!(
        PublicKey::from_spki_pem("-----BEGIN PRIVATE KEY-----\nAAAA\n-----END PRIVATE KEY-----\n"),
        Err(VerifyError::PrivateKeyPem)
    );
    assert_eq!(
        PublicKey::from_spki_pem("-----BEGIN PUBLIC KEY-----\n!!!!\n-----END PUBLIC KEY-----\n"),
        Err(VerifyError::PemBase64)
    );
    assert_eq!(
        PublicKey::from_spki_pem("not a pem block"),
        Err(VerifyError::PemFraming)
    );
}

#[test]
fn rfc8032_test_key_is_rejected_when_the_guard_is_on() {
    let test_key = PublicKey::from_hex(RFC8032_TEST_PUBLIC_KEY_HEX).expect("rfc8032");
    assert!(test_key.is_rfc8032_test_key());
    assert_eq!(
        test_key.reject_rfc8032_test_key(),
        Err(VerifyError::Rfc8032TestKey)
    );
    let signature = bosun_core::decode_hex(RFC8032_EMPTY_SIGNATURE).expect("sig");
    assert_eq!(
        test_key.verify_rejecting_rfc8032_test_key(b"", &signature),
        Err(VerifyError::Rfc8032TestKey)
    );
    test_key
        .verify(b"", &signature)
        .expect("canonical fixture still verifies");

    let other = PublicKey::from_hex(RFC8032_ONE_BYTE_PUBLIC).expect("other");
    other.reject_rfc8032_test_key().expect("other key");
    other
        .verify_hex(b"r", RFC8032_ONE_BYTE_SIGNATURE)
        .expect("one-byte vector");
}

#[test]
fn domain_tag_replay_and_bad_tags_are_rejected() {
    let key = PublicKey::from_hex(RFC8032_TEST_PUBLIC_KEY_HEX).expect("rfc8032");
    let signature = bosun_core::decode_hex(RFC8032_EMPTY_SIGNATURE).expect("sig");
    assert_eq!(
        frame_domain_payload(b"", b"payload"),
        Err(VerifyError::EmptyDomainTag)
    );
    let long_tag = vec![b'x'; 256];
    assert_eq!(
        frame_domain_payload(&long_tag, b"payload"),
        Err(VerifyError::DomainTagLength { got: 256 })
    );

    let framed = frame_domain_payload(b"bosun.alpha", b"").expect("frame");
    assert_eq!(framed[0], 11);
    assert_eq!(&framed[1..12], b"bosun.alpha");
    assert_eq!(framed[12], 0x00);
    assert_eq!(&framed[13..], b"");

    assert_eq!(
        key.verify_domain(b"bosun.alpha", b"", &signature),
        Err(VerifyError::SignatureRejected)
    );
    assert_eq!(
        key.verify_domain(b"bosun.beta", b"", &signature),
        Err(VerifyError::SignatureRejected)
    );
    key.verify(b"", &signature).expect("raw payload");
}
