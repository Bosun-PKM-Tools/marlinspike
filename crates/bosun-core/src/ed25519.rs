//! Offline Ed25519 public-key verification.
//!
//! A public key is 32 bytes of lowercase or uppercase hex, or an SPKI PEM
//! block. The payload is the raw bytes the caller supplies. Verification uses
//! `verify_strict`, which rejects small-order keys and malleable signatures.
//! A domain tag is framed as `u8(len(tag)) || tag || 0x00 || payload`.
//! Callers that must refuse the RFC 8032 section 7.1 test key can call
//! `reject_rfc8032_test_key`. This module holds no signing key.

use ed25519_dalek::{Signature, VerifyingKey};
use thiserror::Error;

const SPKI_PREFIX: &[u8] = &[
    0x30, 0x2a, 0x30, 0x05, 0x06, 0x03, 0x2b, 0x65, 0x70, 0x03, 0x21, 0x00,
];

/// RFC 8032 section 7.1 first public key, as lowercase hex.
pub const RFC8032_TEST_PUBLIC_KEY_HEX: &str =
    "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a";

const RFC8032_TEST_PUBLIC_KEY: [u8; 32] = [
    0xd7, 0x5a, 0x98, 0x01, 0x82, 0xb1, 0x0a, 0xb7, 0xd5, 0x4b, 0xfe, 0xd3, 0xc9, 0x64, 0x07, 0x3a,
    0x0e, 0xe1, 0x72, 0xf3, 0xda, 0xa6, 0x23, 0x25, 0xaf, 0x02, 0x1a, 0x68, 0xf7, 0x07, 0x51, 0x1a,
];

/// Ed25519 public key bytes.
#[derive(Clone, Copy, PartialEq, Eq)]
pub struct PublicKey([u8; 32]);

impl std::fmt::Debug for PublicKey {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(formatter, "PublicKey({})", self.to_hex())
    }
}

impl PublicKey {
    /// Decode a 32-byte public key from hex.
    pub fn from_hex(text: &str) -> Result<Self, VerifyError> {
        let raw = decode_hex(text)?;
        let bytes: [u8; 32] = raw
            .as_slice()
            .try_into()
            .map_err(|_| VerifyError::PublicKeyLength { got: raw.len() })?;
        Self::from_raw(bytes)
    }

    /// Decode a public key from an SPKI `BEGIN PUBLIC KEY` PEM block.
    pub fn from_spki_pem(pem: &str) -> Result<Self, VerifyError> {
        let trimmed = pem.trim();
        if trimmed.to_ascii_uppercase().contains("PRIVATE KEY") {
            return Err(VerifyError::PrivateKeyPem);
        }
        const BEGIN: &str = "-----BEGIN PUBLIC KEY-----";
        const END: &str = "-----END PUBLIC KEY-----";
        let rest = trimmed.strip_prefix(BEGIN).ok_or(VerifyError::PemFraming)?;
        let body = rest.strip_suffix(END).ok_or(VerifyError::PemFraming)?;
        if body.contains("-----") {
            return Err(VerifyError::PemFraming);
        }
        let encoded: String = body
            .chars()
            .filter(|ch| !ch.is_ascii_whitespace())
            .collect();
        let der = base64_decode(&encoded).map_err(|_| VerifyError::PemBase64)?;
        if der.len() != SPKI_PREFIX.len() + 32 || !der.starts_with(SPKI_PREFIX) {
            return Err(VerifyError::PemDer);
        }
        let mut raw = [0u8; 32];
        raw.copy_from_slice(&der[SPKI_PREFIX.len()..]);
        Self::from_raw(raw)
    }

    /// Lowercase hex for the 32 public-key bytes.
    pub fn to_hex(&self) -> String {
        encode_hex(&self.0)
    }

    /// SPKI PEM block for the 32 public-key bytes.
    pub fn to_spki_pem(&self) -> String {
        let mut der = Vec::with_capacity(SPKI_PREFIX.len() + 32);
        der.extend_from_slice(SPKI_PREFIX);
        der.extend_from_slice(&self.0);
        format!(
            "-----BEGIN PUBLIC KEY-----\n{}\n-----END PUBLIC KEY-----\n",
            base64_encode(&der)
        )
    }

    /// True when this key is the RFC 8032 section 7.1 test vector.
    pub fn is_rfc8032_test_key(&self) -> bool {
        self.0 == RFC8032_TEST_PUBLIC_KEY
    }

    /// Fail closed if this key is the RFC 8032 section 7.1 test vector.
    pub fn reject_rfc8032_test_key(&self) -> Result<(), VerifyError> {
        if self.is_rfc8032_test_key() {
            Err(VerifyError::Rfc8032TestKey)
        } else {
            Ok(())
        }
    }

    /// Verify `signature` over `payload` with `verify_strict`.
    pub fn verify(&self, payload: &[u8], signature: &[u8]) -> Result<(), VerifyError> {
        if signature.len() != 64 {
            return Err(VerifyError::SignatureLength {
                got: signature.len(),
            });
        }
        let key = VerifyingKey::from_bytes(&self.0).map_err(|_| VerifyError::InvalidPublicKey)?;
        let sig = Signature::from_slice(signature).map_err(|_| VerifyError::SignatureEncoding)?;
        key.verify_strict(payload, &sig)
            .map_err(|_| VerifyError::SignatureRejected)
    }

    /// Verify a hex signature over `payload`.
    pub fn verify_hex(&self, payload: &[u8], signature_hex: &str) -> Result<(), VerifyError> {
        let signature = decode_hex(signature_hex)?;
        self.verify(payload, &signature)
    }

    /// Reject the RFC 8032 test key, then verify `signature` over `payload`.
    pub fn verify_rejecting_rfc8032_test_key(
        &self,
        payload: &[u8],
        signature: &[u8],
    ) -> Result<(), VerifyError> {
        self.reject_rfc8032_test_key()?;
        self.verify(payload, signature)
    }

    /// Verify `signature` over the domain-separated payload.
    ///
    /// The signed bytes are `u8(len(tag)) || tag || 0x00 || payload`.
    /// `tag` must contain 1 to 255 bytes.
    pub fn verify_domain(
        &self,
        tag: &[u8],
        payload: &[u8],
        signature: &[u8],
    ) -> Result<(), VerifyError> {
        let framed = frame_domain_payload(tag, payload)?;
        self.verify(&framed, signature)
    }

    /// Verify a hex signature over the domain-separated payload.
    pub fn verify_domain_hex(
        &self,
        tag: &[u8],
        payload: &[u8],
        signature_hex: &str,
    ) -> Result<(), VerifyError> {
        let signature = decode_hex(signature_hex)?;
        self.verify_domain(tag, payload, &signature)
    }

    fn from_raw(bytes: [u8; 32]) -> Result<Self, VerifyError> {
        VerifyingKey::from_bytes(&bytes).map_err(|_| VerifyError::InvalidPublicKey)?;
        Ok(Self(bytes))
    }
}

/// Frame `tag` and `payload` as `u8(len(tag)) || tag || 0x00 || payload`.
pub fn frame_domain_payload(tag: &[u8], payload: &[u8]) -> Result<Vec<u8>, VerifyError> {
    if tag.is_empty() {
        return Err(VerifyError::EmptyDomainTag);
    }
    if tag.len() > 255 {
        return Err(VerifyError::DomainTagLength { got: tag.len() });
    }
    let mut framed = Vec::with_capacity(1 + tag.len() + 1 + payload.len());
    framed.push(tag.len() as u8);
    framed.extend_from_slice(tag);
    framed.push(0x00);
    framed.extend_from_slice(payload);
    Ok(framed)
}

/// Decode even-length hex. Uppercase and lowercase digits are both accepted.
pub fn decode_hex(text: &str) -> Result<Vec<u8>, VerifyError> {
    let bytes = text.as_bytes();
    if bytes.len() % 2 != 0 {
        return Err(VerifyError::OddHex { len: bytes.len() });
    }
    let mut out = Vec::with_capacity(bytes.len() / 2);
    let mut index = 0;
    while index < bytes.len() {
        let hi = hex_val(bytes[index])?;
        let lo = hex_val(bytes[index + 1])?;
        out.push((hi << 4) | lo);
        index += 2;
    }
    Ok(out)
}

/// Failure while decoding a public key or verifying a signature.
#[derive(Debug, Error, PartialEq, Eq)]
pub enum VerifyError {
    #[error("hex text has length {len}, which is not even")]
    OddHex { len: usize },
    #[error("hex text contains a non-hex digit")]
    BadHexDigit,
    #[error("public key is {got} bytes, expected 32")]
    PublicKeyLength { got: usize },
    #[error("public key is not a valid Ed25519 point")]
    InvalidPublicKey,
    #[error("signature is {got} bytes, expected 64")]
    SignatureLength { got: usize },
    #[error("signature bytes are not a 64-byte Ed25519 signature")]
    SignatureEncoding,
    #[error("signature was rejected")]
    SignatureRejected,
    #[error("PEM block is missing the public key header")]
    PemFraming,
    #[error("PEM body is not valid base64")]
    PemBase64,
    #[error("PEM block is not an Ed25519 SPKI public key")]
    PemDer,
    #[error("PEM block contains a private key")]
    PrivateKeyPem,
    #[error("domain tag is empty")]
    EmptyDomainTag,
    #[error("domain tag is {got} bytes, expected 1 to 255")]
    DomainTagLength { got: usize },
    #[error("public key matches the RFC 8032 section 7.1 test vector")]
    Rfc8032TestKey,
}

fn hex_val(byte: u8) -> Result<u8, VerifyError> {
    match byte {
        b'0'..=b'9' => Ok(byte - b'0'),
        b'a'..=b'f' => Ok(byte - b'a' + 10),
        b'A'..=b'F' => Ok(byte - b'A' + 10),
        _ => Err(VerifyError::BadHexDigit),
    }
}

fn encode_hex(bytes: &[u8]) -> String {
    const HEX: &[u8; 16] = b"0123456789abcdef";
    let mut out = String::with_capacity(bytes.len() * 2);
    for byte in bytes {
        out.push(HEX[(byte >> 4) as usize] as char);
        out.push(HEX[(byte & 0x0f) as usize] as char);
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

fn base64_decode(text: &str) -> Result<Vec<u8>, ()> {
    let bytes = text.as_bytes();
    if bytes.is_empty() || bytes.len() % 4 != 0 {
        return Err(());
    }
    let mut out = Vec::with_capacity(bytes.len() / 4 * 3);
    let chunks = bytes.len() / 4;
    for (index, chunk) in bytes.chunks(4).enumerate() {
        let pad = if chunk[2] == b'=' {
            2
        } else if chunk[3] == b'=' {
            1
        } else {
            0
        };
        if pad > 0 && index + 1 != chunks {
            return Err(());
        }
        if pad == 2 && chunk[3] != b'=' {
            return Err(());
        }
        let c0 = b64_val(chunk[0])?;
        let c1 = b64_val(chunk[1])?;
        let c2 = if pad == 2 { 0 } else { b64_val(chunk[2])? };
        let c3 = if pad >= 1 { 0 } else { b64_val(chunk[3])? };
        let packed = ((c0 as u32) << 18) | ((c1 as u32) << 12) | ((c2 as u32) << 6) | c3 as u32;
        out.push((packed >> 16) as u8);
        if pad < 2 {
            out.push((packed >> 8) as u8);
        }
        if pad < 1 {
            out.push(packed as u8);
        }
    }
    Ok(out)
}

fn b64_val(byte: u8) -> Result<u8, ()> {
    match byte {
        b'A'..=b'Z' => Ok(byte - b'A'),
        b'a'..=b'z' => Ok(byte - b'a' + 26),
        b'0'..=b'9' => Ok(byte - b'0' + 52),
        b'+' => Ok(62),
        b'/' => Ok(63),
        _ => Err(()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use ed25519_dalek::{Signer, SigningKey};

    // RFC 8032 section 7.1, first public verification record. Empty message.
    const PUBLIC_HEX: &str = RFC8032_TEST_PUBLIC_KEY_HEX;
    const SIGNATURE_HEX: &str = "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b";
    const PUBLIC_PEM: &str = "-----BEGIN PUBLIC KEY-----\nMCowBQYDK2VwAyEA11qYAYKxCrfVS/7TyWQHOg7hcvPapiMlrwIaaPcHURo=\n-----END PUBLIC KEY-----\n";
    const SECRET_HEX: &str = "9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60";
    const OTHER_PUBLIC_HEX: &str =
        "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c";

    fn signing_key() -> SigningKey {
        let raw = decode_hex(SECRET_HEX).expect("secret");
        let bytes: [u8; 32] = raw.as_slice().try_into().expect("32-byte seed");
        SigningKey::from_bytes(&bytes)
    }

    fn add_group_order(signature: &mut [u8]) {
        const ORDER: [u8; 32] = [
            0xed, 0xd3, 0xf5, 0x5c, 0x1a, 0x63, 0x12, 0x58, 0xd6, 0x9c, 0xf7, 0xa2, 0xde, 0xf9,
            0xde, 0x14, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
            0x00, 0x00, 0x00, 0x10,
        ];
        let mut carry = 0u16;
        for index in 0..32 {
            let sum = signature[32 + index] as u16 + ORDER[index] as u16 + carry;
            signature[32 + index] = sum as u8;
            carry = sum >> 8;
        }
        assert_eq!(carry, 0);
    }

    #[test]
    fn spki_pem_round_trips_and_verifies_the_rfc8032_empty_message() {
        let key = PublicKey::from_hex(PUBLIC_HEX).expect("hex");
        let upper = PublicKey::from_hex(&PUBLIC_HEX.to_ascii_uppercase()).expect("upper");
        assert_eq!(key, upper);
        assert_eq!(key.to_hex(), PUBLIC_HEX);
        assert_eq!(key.to_spki_pem(), PUBLIC_PEM);
        let from_pem = PublicKey::from_spki_pem(PUBLIC_PEM).expect("pem");
        assert_eq!(from_pem, key);
        key.verify_hex(b"", SIGNATURE_HEX).expect("signature");

        let mut signature = decode_hex(SIGNATURE_HEX).expect("sig");
        let last = signature.len() - 1;
        signature[last] ^= 0x01;
        assert_eq!(
            key.verify(b"", &signature),
            Err(VerifyError::SignatureRejected)
        );
    }

    #[test]
    fn private_key_pem_and_bad_hex_are_rejected() {
        let pem = "-----BEGIN PRIVATE KEY-----\nAAAA\n-----END PRIVATE KEY-----\n";
        assert_eq!(
            PublicKey::from_spki_pem(pem),
            Err(VerifyError::PrivateKeyPem)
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
    }

    #[test]
    fn invalid_pem_blocks_are_rejected() {
        assert_eq!(
            PublicKey::from_spki_pem("not a pem block"),
            Err(VerifyError::PemFraming)
        );
        assert_eq!(
            PublicKey::from_spki_pem(
                "-----BEGIN PUBLIC KEY-----\n!!!!\n-----END PUBLIC KEY-----\n"
            ),
            Err(VerifyError::PemBase64)
        );
        assert_eq!(
            PublicKey::from_spki_pem(
                "-----BEGIN PUBLIC KEY-----\nMCowBQYDK2VwAyEA\n-----END PUBLIC KEY-----\n"
            ),
            Err(VerifyError::PemDer)
        );
        let mixed = "-----BEGIN PUBLIC KEY-----\nMCowBQYDK2VwAyEA11qYAYKxCrfVS/7TyWQHOg7hcvPapiMlrwIaaPcHURo=\n-----END PUBLIC KEY-----\n-----BEGIN PUBLIC KEY-----\nAAAA\n-----END PUBLIC KEY-----\n";
        assert_eq!(
            PublicKey::from_spki_pem(mixed),
            Err(VerifyError::PemFraming)
        );
    }

    #[test]
    fn malleable_and_corrupted_signatures_are_rejected() {
        let key = PublicKey::from_hex(PUBLIC_HEX).expect("hex");
        let mut signature = decode_hex(SIGNATURE_HEX).expect("sig");
        add_group_order(&mut signature);
        assert_eq!(
            key.verify(b"", &signature),
            Err(VerifyError::SignatureRejected)
        );

        let mut flipped = decode_hex(SIGNATURE_HEX).expect("sig");
        flipped[0] ^= 0x80;
        assert_eq!(
            key.verify(b"", &flipped),
            Err(VerifyError::SignatureRejected)
        );

        assert_eq!(
            key.verify(b"", &[0u8; 63]),
            Err(VerifyError::SignatureLength { got: 63 })
        );
        assert_eq!(
            key.verify(b"", &[0u8; 64]),
            Err(VerifyError::SignatureRejected)
        );
    }

    #[test]
    fn small_order_public_key_fails_closed() {
        let mut identity = [0u8; 32];
        identity[0] = 1;
        match PublicKey::from_hex(&encode_hex(&identity)) {
            Err(VerifyError::InvalidPublicKey) => {}
            Ok(key) => {
                let signature = decode_hex(SIGNATURE_HEX).expect("sig");
                assert_eq!(
                    key.verify(b"", &signature),
                    Err(VerifyError::SignatureRejected)
                );
            }
            Err(other) => panic!("unexpected identity key error: {other:?}"),
        }
    }

    #[test]
    fn rfc8032_test_key_guard_fails_closed() {
        let test_key = PublicKey::from_hex(PUBLIC_HEX).expect("hex");
        assert!(test_key.is_rfc8032_test_key());
        assert_eq!(
            test_key.reject_rfc8032_test_key(),
            Err(VerifyError::Rfc8032TestKey)
        );
        let signature = decode_hex(SIGNATURE_HEX).expect("sig");
        assert_eq!(
            test_key.verify_rejecting_rfc8032_test_key(b"", &signature),
            Err(VerifyError::Rfc8032TestKey)
        );
        test_key.verify(b"", &signature).expect("fixture path");

        let other = PublicKey::from_hex(OTHER_PUBLIC_HEX).expect("other");
        assert!(!other.is_rfc8032_test_key());
        other.reject_rfc8032_test_key().expect("other key");
    }

    #[test]
    fn domain_tag_framing_and_replay_are_checked() {
        let key = PublicKey::from_hex(PUBLIC_HEX).expect("hex");
        let payload = b"bosun-core";
        assert_eq!(
            frame_domain_payload(b"", payload),
            Err(VerifyError::EmptyDomainTag)
        );
        let long_tag = vec![b'a'; 256];
        assert_eq!(
            frame_domain_payload(&long_tag, payload),
            Err(VerifyError::DomainTagLength { got: 256 })
        );

        let tag_a = b"bosun.alpha";
        let tag_b = b"bosun.beta";
        let framed = frame_domain_payload(tag_a, payload).expect("frame");
        assert_eq!(framed[0], tag_a.len() as u8);
        assert_eq!(&framed[1..1 + tag_a.len()], tag_a);
        assert_eq!(framed[1 + tag_a.len()], 0x00);
        assert_eq!(&framed[2 + tag_a.len()..], payload);

        let signature = signing_key().sign(&framed);
        key.verify_domain(tag_a, payload, &signature.to_bytes())
            .expect("same domain");
        assert_eq!(
            key.verify_domain(tag_b, payload, &signature.to_bytes()),
            Err(VerifyError::SignatureRejected)
        );
        assert_eq!(
            key.verify(payload, &signature.to_bytes()),
            Err(VerifyError::SignatureRejected)
        );
        assert_eq!(
            key.verify_domain(b"", payload, &signature.to_bytes()),
            Err(VerifyError::EmptyDomainTag)
        );
        assert_eq!(
            key.verify_domain(&long_tag, payload, &signature.to_bytes()),
            Err(VerifyError::DomainTagLength { got: 256 })
        );
    }
}
