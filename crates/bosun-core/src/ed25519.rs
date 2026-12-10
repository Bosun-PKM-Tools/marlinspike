//! Offline Ed25519 public-key verification.
//!
//! A public key is 32 bytes of lowercase or uppercase hex, or an SPKI PEM
//! block. The payload is the raw bytes the caller supplies. This module holds
//! no signing key.

use ed25519_dalek::{Signature, Verifier, VerifyingKey};
use thiserror::Error;

const SPKI_PREFIX: &[u8] = &[
    0x30, 0x2a, 0x30, 0x05, 0x06, 0x03, 0x2b, 0x65, 0x70, 0x03, 0x21, 0x00,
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

    /// Verify `signature` over `payload`.
    pub fn verify(&self, payload: &[u8], signature: &[u8]) -> Result<(), VerifyError> {
        if signature.len() != 64 {
            return Err(VerifyError::SignatureLength {
                got: signature.len(),
            });
        }
        let key = VerifyingKey::from_bytes(&self.0).map_err(|_| VerifyError::InvalidPublicKey)?;
        let sig = Signature::from_slice(signature).map_err(|_| VerifyError::SignatureEncoding)?;
        key.verify(payload, &sig)
            .map_err(|_| VerifyError::SignatureRejected)
    }

    /// Verify a hex signature over `payload`.
    pub fn verify_hex(&self, payload: &[u8], signature_hex: &str) -> Result<(), VerifyError> {
        let signature = decode_hex(signature_hex)?;
        self.verify(payload, &signature)
    }

    fn from_raw(bytes: [u8; 32]) -> Result<Self, VerifyError> {
        VerifyingKey::from_bytes(&bytes).map_err(|_| VerifyError::InvalidPublicKey)?;
        Ok(Self(bytes))
    }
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

    // RFC 8032 section 7.1, first public verification record. Empty message.
    const PUBLIC_HEX: &str = "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a";
    const SIGNATURE_HEX: &str = "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b";
    const PUBLIC_PEM: &str = "-----BEGIN PUBLIC KEY-----\nMCowBQYDK2VwAyEA11qYAYKxCrfVS/7TyWQHOg7hcvPapiMlrwIaaPcHURo=\n-----END PUBLIC KEY-----\n";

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
}
