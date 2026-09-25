use crate::kind::SyntaxKind;

/// Byte-span token over the original source. Every input byte belongs to exactly one token.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Token {
    pub kind: SyntaxKind,
    pub start: usize,
    pub len: usize,
}

/// Lex `source` into a complete covering of tokens. No byte is skipped.
///
/// `$pkm` / `$realm` / `$lore` / `$recipe` scopes are emitted as single
/// [`SyntaxKind::Ident`] tokens so dual-scope frontmatter round-trips losslessly.
pub fn tokenize(source: &str) -> Vec<Token> {
    let mut lexer = Lexer {
        src: source,
        pos: 0,
        after_newline: true,
        in_leading_blockquote: false,
        after_list_marker: false,
    };
    let mut tokens = Vec::new();
    while let Some(tok) = lexer.next_token() {
        tokens.push(tok);
    }
    tokens
}

struct Lexer<'a> {
    src: &'a str,
    pos: usize,
    after_newline: bool,
    /// True while consuming leading `>` / spaces of a Markdown blockquote line.
    in_leading_blockquote: bool,
    /// True after a line-leading `-` / `*` (and its following trivia) so `[ ]`
    /// / `[x]` checklist markers lex as dedicated task tokens.
    after_list_marker: bool,
}

fn is_ident_start(c: char) -> bool {
    c.is_ascii_alphabetic() || c == '_'
}

fn is_ident_continue(c: char) -> bool {
    c.is_ascii_alphanumeric() || c == '_' || c == '-'
}

/// Match a 3-byte Trice task marker (`[ ]`, `[/]`, `[x]`/`[X]`, `[-]`, `[!]`).
fn match_task_marker(s: &str) -> Option<(SyntaxKind, usize)> {
    let bytes = s.as_bytes();
    if bytes.len() < 3 || bytes[0] != b'[' || bytes[2] != b']' {
        return None;
    }
    let kind = match bytes[1] {
        b' ' => SyntaxKind::TaskUnchecked,
        b'/' => SyntaxKind::TaskInProgress,
        b'x' | b'X' => SyntaxKind::TaskCompleted,
        b'-' => SyntaxKind::TaskCancelled,
        b'!' => SyntaxKind::TaskBlocked,
        _ => return None,
    };
    Some((kind, 3))
}

fn ident_len(s: &str) -> usize {
    let mut chars = s.chars();
    match chars.next() {
        Some(c) if is_ident_start(c) => {
            c.len_utf8()
                + chars
                    .take_while(|c| is_ident_continue(*c))
                    .map(|c| c.len_utf8())
                    .sum::<usize>()
        }
        _ => 0,
    }
}

impl<'a> Lexer<'a> {
    fn rest(&self) -> &'a str {
        &self.src[self.pos..]
    }

    fn emit(&mut self, kind: SyntaxKind, len: usize) -> Token {
        let start = self.pos;
        self.pos += len;
        match kind {
            SyntaxKind::Newline => {
                self.after_newline = true;
                self.in_leading_blockquote = false;
                self.after_list_marker = false;
            }
            SyntaxKind::Whitespace => {}
            SyntaxKind::BlockquoteMark => {
                self.after_newline = false;
                self.in_leading_blockquote = true;
                self.after_list_marker = false;
            }
            SyntaxKind::Dash | SyntaxKind::Asterisk
                if self.after_newline || self.in_leading_blockquote =>
            {
                self.after_newline = false;
                self.in_leading_blockquote = false;
                self.after_list_marker = true;
            }
            _ => {
                self.after_newline = false;
                self.in_leading_blockquote = false;
                self.after_list_marker = false;
            }
        }
        Token { kind, start, len }
    }

    fn next_token(&mut self) -> Option<Token> {
        if self.pos >= self.src.len() {
            return None;
        }
        let rest = self.rest();

        if rest.starts_with("\r\n") {
            return Some(self.emit(SyntaxKind::Newline, 2));
        }
        if rest.starts_with('\n') || rest.starts_with('\r') {
            return Some(self.emit(SyntaxKind::Newline, 1));
        }

        if rest.starts_with(' ') || rest.starts_with('\t') {
            let n: usize = rest
                .chars()
                .take_while(|c| *c == ' ' || *c == '\t')
                .map(|c| c.len_utf8())
                .sum();
            return Some(self.emit(SyntaxKind::Whitespace, n));
        }

        if self.after_list_marker {
            if let Some((kind, len)) = match_task_marker(rest) {
                return Some(self.emit(kind, len));
            }
        }

        if self.after_newline {
            if let Some(after) = rest.strip_prefix("---") {
                if after.is_empty()
                    || after.starts_with('\n')
                    || after.starts_with('\r')
                    || after.starts_with("\r\n")
                {
                    return Some(self.emit(SyntaxKind::Fence, 3));
                }
            }
            if rest.starts_with('#') {
                let n = rest.chars().take_while(|c| *c == '#').count();
                return Some(self.emit(SyntaxKind::HeadingMarks, n));
            }
        }

        if (self.after_newline || self.in_leading_blockquote) && rest.starts_with('>') {
            return Some(self.emit(SyntaxKind::BlockquoteMark, 1));
        }

        if rest.starts_with(":::") {
            return Some(self.emit(SyntaxKind::MacroFence, 3));
        }
        if rest.starts_with(':') {
            return Some(self.emit(SyntaxKind::Colon, 1));
        }
        if rest.starts_with('-') {
            return Some(self.emit(SyntaxKind::Dash, 1));
        }
        if rest.starts_with('*') {
            return Some(self.emit(SyntaxKind::Asterisk, 1));
        }
        if rest.starts_with('"') || rest.starts_with('\'') {
            return Some(self.emit(SyntaxKind::Quote, 1));
        }
        if rest.starts_with('[') {
            return Some(self.emit(SyntaxKind::LBracket, 1));
        }
        if rest.starts_with(']') {
            return Some(self.emit(SyntaxKind::RBracket, 1));
        }

        // Dual-scope namespaces: `$pkm`, `$realm`, `$lore`, `$recipe`, …
        if rest.as_bytes().first() == Some(&b'$') {
            if let Some(tail) = rest.get(1..) {
                let n = ident_len(tail);
                if n > 0 {
                    return Some(self.emit(SyntaxKind::Ident, 1 + n));
                }
            }
        }

        let n = ident_len(rest);
        if n > 0 {
            return Some(self.emit(SyntaxKind::Ident, n));
        }

        if rest.chars().next().is_some_and(|c| c.is_ascii_digit()) {
            let n = rest.chars().take_while(|c| c.is_ascii_digit()).count();
            return Some(self.emit(SyntaxKind::Number, n));
        }

        let ch = rest.chars().next().expect("rest non-empty");
        Some(self.emit(SyntaxKind::Text, ch.len_utf8()))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tokens_cover_every_byte_including_dollar_scopes() {
        let src = "---\n$pkm:\n  title: X\n$realm:\n  zone: dock\n---\n";
        let tokens = tokenize(src);
        let covered: usize = tokens.iter().map(|t| t.len).sum();
        assert_eq!(covered, src.len());
        let text = |t: &Token| &src[t.start..t.start + t.len];
        let idents: Vec<&str> = tokens
            .iter()
            .filter(|t| t.kind == SyntaxKind::Ident)
            .map(text)
            .collect();
        assert!(idents.contains(&"$pkm"));
        assert!(idents.contains(&"$realm"));
    }

    #[test]
    fn crlf_newlines_are_single_tokens() {
        let src = "---\r\n$pkm:\r\n  title: X\r\n---\r\n";
        let tokens = tokenize(src);
        assert!(tokens
            .iter()
            .any(|t| t.kind == SyntaxKind::Newline && t.len == 2));
        let covered: usize = tokens.iter().map(|t| t.len).sum();
        assert_eq!(covered, src.len());
    }

    #[test]
    fn checklist_prefixes_emit_distinct_task_tokens() {
        let src = "- [ ] pending\n* [x] done\n\t- [/] active\n    - [-] dropped\n        - [!] blocked\n* [X] also-done\n";
        let tokens = tokenize(src);
        let covered: usize = tokens.iter().map(|t| t.len).sum();
        assert_eq!(covered, src.len());

        let text = |t: &Token| &src[t.start..t.start + t.len];
        let tasks: Vec<(SyntaxKind, &str)> = tokens
            .iter()
            .filter(|t| t.kind.is_task())
            .map(|t| (t.kind, text(t)))
            .collect();
        assert_eq!(
            tasks,
            vec![
                (SyntaxKind::TaskUnchecked, "[ ]"),
                (SyntaxKind::TaskCompleted, "[x]"),
                (SyntaxKind::TaskInProgress, "[/]"),
                (SyntaxKind::TaskCancelled, "[-]"),
                (SyntaxKind::TaskBlocked, "[!]"),
                (SyntaxKind::TaskCompleted, "[X]"),
            ]
        );

        // Surrounding trivia (indent, list markers, spaces) stay independent tokens.
        assert!(tokens.iter().any(|t| t.kind == SyntaxKind::Dash));
        assert!(tokens.iter().any(|t| t.kind == SyntaxKind::Asterisk));
        assert!(tokens
            .iter()
            .any(|t| t.kind == SyntaxKind::Whitespace && text(t).contains('\t')));
    }

    #[test]
    fn wikilinks_and_tags_are_not_task_tokens() {
        let src = "- [ ] see [[Harbor Log]] @due(2026-09-16) @priority(high)\n";
        let tokens = tokenize(src);
        let covered: usize = tokens.iter().map(|t| t.len).sum();
        assert_eq!(covered, src.len());
        let task_count = tokens.iter().filter(|t| t.kind.is_task()).count();
        assert_eq!(task_count, 1);
        let text = |t: &Token| &src[t.start..t.start + t.len];
        assert!(tokens.iter().any(|t| text(t) == "["));
        assert!(tokens.iter().any(|t| text(t) == "]"));
    }

    #[test]
    fn transclusion_fences_are_three_colon_tokens() {
        let src = ":::logbook:agenda[2026-09-16]:::\n";
        let tokens = tokenize(src);
        let covered: usize = tokens.iter().map(|t| t.len).sum();
        assert_eq!(covered, src.len());
        let fences: Vec<&Token> = tokens
            .iter()
            .filter(|t| t.kind == SyntaxKind::MacroFence)
            .collect();
        assert_eq!(fences.len(), 2);
        assert_eq!(fences[0].len, 3);
        assert!(tokens.iter().any(|t| t.kind == SyntaxKind::LBracket));
        assert!(tokens.iter().any(|t| t.kind == SyntaxKind::RBracket));
        // Surrounding newline stays trivia — not part of the fence token.
        assert!(tokens
            .iter()
            .any(|t| t.kind == SyntaxKind::Newline && t.start + t.len == src.len()));
    }
}
