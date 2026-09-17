//! Age envelopes for sovereign vault note bodies.
//!
//! Plaintext YAML frontmatter (`$pkm` and dual-scope blocks) stays readable for
//! indexing. Only the Markdown body is encrypted with [`age`], then stored in a
//! fenced code block tagged `age` as ASCII-armored ciphertext.
//!
//! Recipients and identities are the age API surface (X25519 asymmetric keys or
//! scrypt passphrase wrappers). Vault key *labels* may use RFC 9562 UUIDv7
//! identifiers; those labels are orthogonal to the cryptographic material.

use std::io::{Read, Write};

use age::armor::{ArmoredReader, ArmoredWriter, Format};
use age::{Decryptor, Encryptor, Identity, Recipient};
use thiserror::Error;

const AGE_FENCE_LANG: &str = "age";

/// Errors from vault payload encryption and note envelope wrapping.
#[derive(Debug, Error)]
pub enum CryptoError {
    #[error("at least one age recipient is required")]
    NoRecipients,
    #[error("at least one age identity is required")]
    NoIdentities,
    #[error(transparent)]
    Encrypt(#[from] age::EncryptError),
    #[error(transparent)]
    Decrypt(#[from] age::DecryptError),
    #[error(transparent)]
    Io(#[from] std::io::Error),
    #[error("armored ciphertext is not valid UTF-8")]
    InvalidArmorUtf8,
    #[error("document has unclosed YAML frontmatter fence")]
    UnclosedFrontmatter,
    #[error("encrypted note body is missing a ```age fence")]
    MissingAgeFence,
    #[error("decrypted body is not valid UTF-8")]
    InvalidBodyUtf8,
}

/// Encrypt `plaintext` to `recipients` and return ASCII-armored age ciphertext.
pub fn encrypt_vault_payload(
    plaintext: &[u8],
    recipients: &[&dyn Recipient],
) -> Result<String, CryptoError> {
    if recipients.is_empty() {
        return Err(CryptoError::NoRecipients);
    }

    let encryptor = Encryptor::with_recipients(recipients.iter().copied())
        .expect("recipients non-empty");

    let mut encrypted = Vec::new();
    let armored = ArmoredWriter::wrap_output(&mut encrypted, Format::AsciiArmor)?;
    let mut writer = encryptor.wrap_output(armored)?;
    writer.write_all(plaintext)?;
    writer.finish()?.finish()?;

    String::from_utf8(encrypted).map_err(|_| CryptoError::InvalidArmorUtf8)
}

/// Decrypt ASCII-armored age ciphertext with any matching `identities`.
pub fn decrypt_vault_payload(
    armored: &str,
    identities: &[&dyn Identity],
) -> Result<Vec<u8>, CryptoError> {
    if identities.is_empty() {
        return Err(CryptoError::NoIdentities);
    }

    let decryptor = Decryptor::new(ArmoredReader::new(armored.as_bytes()))?;
    let mut reader = decryptor.decrypt(identities.iter().copied())?;
    let mut decrypted = Vec::new();
    reader.read_to_end(&mut decrypted)?;
    Ok(decrypted)
}

/// Encrypt a sovereign vault note: keep frontmatter plaintext, age-encrypt the body.
///
/// The body is replaced with a Markdown fence whose language tag is `age` and
/// whose contents are ASCII-armored age ciphertext (`BEGIN AGE ENCRYPTED FILE`).
pub fn encrypt_vault_note(
    document: &str,
    recipients: &[&dyn Recipient],
) -> Result<String, CryptoError> {
    let (frontmatter, body) = split_frontmatter_and_body(document)?;
    let armored = encrypt_vault_payload(body.as_bytes(), recipients)?;
    Ok(format!("{frontmatter}{}", wrap_age_fence(&armored)))
}

/// Decrypt a note produced by [`encrypt_vault_note`], restoring the original body.
pub fn decrypt_vault_note(
    document: &str,
    identities: &[&dyn Identity],
) -> Result<String, CryptoError> {
    let (frontmatter, body) = split_frontmatter_and_body(document)?;
    let armored = extract_age_fence(&body)?;
    let plaintext = decrypt_vault_payload(armored, identities)?;
    let body = String::from_utf8(plaintext).map_err(|_| CryptoError::InvalidBodyUtf8)?;
    Ok(format!("{frontmatter}{body}"))
}

/// Split `document` into `(frontmatter_including_fences, body)`.
///
/// Frontmatter is the opening `---` … closing `---` block (with newlines).
/// Documents without a leading fence treat the entire string as body.
pub fn split_frontmatter_and_body(document: &str) -> Result<(String, String), CryptoError> {
    let (fm, body) = split_frontmatter_and_body_str(document)?;
    Ok((fm.to_string(), body.to_string()))
}

fn split_frontmatter_and_body_str(document: &str) -> Result<(&str, &str), CryptoError> {
    if !document.starts_with("---") {
        return Ok(("", document));
    }

    let after_open = if document.starts_with("---\r\n") {
        5
    } else if document.starts_with("---\n") {
        4
    } else {
        // Bare `---` without a following newline is not a YAML fence.
        return Ok(("", document));
    };

    let rest = &document[after_open..];
    let mut search_from = 0usize;
    while let Some(rel) = rest[search_from..].find("---") {
        let abs = search_from + rel;
        let at_line_start = abs == 0 || rest.as_bytes()[abs - 1] == b'\n';
        if !at_line_start {
            search_from = abs + 3;
            continue;
        }

        let after_close = abs + 3;
        let fence_end = if rest[after_close..].starts_with("\r\n") {
            after_close + 2
        } else if rest[after_close..].starts_with('\n') {
            after_close + 1
        } else if after_close == rest.len() {
            after_close
        } else {
            search_from = abs + 3;
            continue;
        };

        let frontmatter_end = after_open + fence_end;
        return Ok((&document[..frontmatter_end], &document[frontmatter_end..]));
    }

    Err(CryptoError::UnclosedFrontmatter)
}

fn wrap_age_fence(armored: &str) -> String {
    let armored = armored.trim_end_matches(['\r', '\n']);
    format!("```{AGE_FENCE_LANG}\n{armored}\n```\n")
}

fn extract_age_fence(body: &str) -> Result<&str, CryptoError> {
    let trimmed = body.trim_start_matches(['\r', '\n', ' ', '\t']);
    let open = format!("```{AGE_FENCE_LANG}");
    let after_open = trimmed
        .strip_prefix(&open)
        .ok_or(CryptoError::MissingAgeFence)?;
    let content = after_open
        .strip_prefix("\r\n")
        .or_else(|| after_open.strip_prefix('\n'))
        .ok_or(CryptoError::MissingAgeFence)?;

    let close_at = content
        .rfind("```")
        .ok_or(CryptoError::MissingAgeFence)?;
    let armored = content[..close_at].trim_end_matches(['\r', '\n']);
    if armored.is_empty() {
        return Err(CryptoError::MissingAgeFence);
    }
    Ok(armored)
}

#[cfg(test)]
mod unit_tests {
    use super::*;

    #[test]
    fn split_preserves_dual_scope_frontmatter() {
        let doc = "---\n$pkm:\n  title: X\n$realm:\n  zone: dock\n---\nSecret body\n";
        let (fm, body) = split_frontmatter_and_body_str(doc).unwrap();
        assert!(fm.contains("$pkm:"));
        assert!(fm.contains("$realm:"));
        assert!(fm.ends_with("---\n"));
        assert_eq!(body, "Secret body\n");
    }
}
