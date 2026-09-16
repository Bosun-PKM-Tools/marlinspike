use rowan::GreenNodeBuilder;

use crate::kind::{SyntaxKind, SyntaxNode};
use crate::lexer::{tokenize, Token};

/// Completed parse: green tree plus non-fatal error messages.
#[derive(Debug, Clone)]
pub struct Parse {
    green: rowan::GreenNode,
    pub errors: Vec<String>,
}

impl Parse {
    pub fn syntax(&self) -> SyntaxNode {
        SyntaxNode::new_root(self.green.clone())
    }

    /// Reconstruct source from the CST. Bit-identical when the lexer covered
    /// the full buffer (trivia-retention invariant).
    pub fn to_source(&self) -> String {
        self.syntax().text().to_string()
    }
}

struct Parser<'a> {
    source: &'a str,
    tokens: Vec<Token>,
    idx: usize,
    builder: GreenNodeBuilder<'static>,
    errors: Vec<String>,
    in_dialogue: bool,
    seen_fountain_scene: bool,
}

impl<'a> Parser<'a> {
    fn peek_kind(&self, offset: usize) -> Option<SyntaxKind> {
        self.tokens.get(self.idx + offset).map(|t| t.kind)
    }

    fn at(&self, kind: SyntaxKind) -> bool {
        self.peek_kind(0) == Some(kind)
    }

    fn at_end(&self) -> bool {
        self.idx >= self.tokens.len()
    }

    fn bump(&mut self) {
        let tok = self.tokens[self.idx];
        self.idx += 1;
        self.builder.token(
            tok.kind.into(),
            &self.source[tok.start..tok.start + tok.len],
        );
    }

    fn eat(&mut self, kind: SyntaxKind) -> bool {
        if self.at(kind) {
            self.bump();
            true
        } else {
            false
        }
    }

    fn parse_root(&mut self) {
        self.builder.start_node(SyntaxKind::Root.into());
        if self.at(SyntaxKind::Fence) {
            self.parse_frontmatter();
        }
        self.parse_body();
        self.builder.finish_node();
    }

    fn parse_frontmatter(&mut self) {
        self.builder.start_node(SyntaxKind::Frontmatter.into());
        self.bump(); // opening fence
        self.eat(SyntaxKind::Newline);
        self.builder
            .start_node(SyntaxKind::FrontmatterBody.into());
        while !self.at_end() && !self.at(SyntaxKind::Fence) {
            if self.at(SyntaxKind::Newline) {
                self.bump();
                continue;
            }
            if self.looks_like_yaml_comment() {
                self.parse_yaml_comment();
                continue;
            }
            self.parse_yaml_item();
        }
        self.builder.finish_node();
        if self.at(SyntaxKind::Fence) {
            self.bump();
        } else {
            self.errors.push("unclosed frontmatter fence".into());
        }
        self.eat(SyntaxKind::Newline);
        self.builder.finish_node();
    }

    fn looks_like_yaml_comment(&self) -> bool {
        let mut i = 0;
        if self.at(SyntaxKind::Whitespace) {
            i = 1;
        }
        self.peek_kind(i) == Some(SyntaxKind::HeadingMarks)
            && self.token_text(self.idx + i).starts_with('#')
    }

    fn parse_yaml_comment(&mut self) {
        self.builder.start_node(SyntaxKind::YamlComment.into());
        while !self.at_end() && !self.at(SyntaxKind::Newline) {
            self.bump();
        }
        self.eat(SyntaxKind::Newline);
        self.builder.finish_node();
    }

    fn parse_yaml_item(&mut self) {
        let mut i = 0;
        if self.at(SyntaxKind::Whitespace) {
            i = 1;
        }
        if self.peek_kind(i) == Some(SyntaxKind::Dash) {
            self.parse_yaml_list_item();
        } else {
            self.parse_yaml_line();
        }
    }

    fn parse_yaml_line(&mut self) {
        self.builder.start_node(SyntaxKind::YamlLine.into());
        self.eat(SyntaxKind::Whitespace);
        self.builder.start_node(SyntaxKind::YamlKey.into());
        if self.at(SyntaxKind::Ident) {
            self.bump();
        } else {
            self.errors.push("expected YAML key".into());
            if !self.at_end() && !self.at(SyntaxKind::Newline) {
                self.bump();
            }
        }
        self.builder.finish_node();
        self.eat(SyntaxKind::Colon);
        if self.at(SyntaxKind::Whitespace) && self.peek_kind(1) != Some(SyntaxKind::Newline) {
            self.bump();
        }
        self.parse_yaml_value();
        // Preserve trailing inline comments / trivia on the line without
        // folding them into YamlValue (so patches replace only the value).
        while !self.at_end() && !self.at(SyntaxKind::Newline) {
            self.bump();
        }
        self.eat(SyntaxKind::Newline);
        self.builder.finish_node();
    }

    fn parse_yaml_list_item(&mut self) {
        self.builder.start_node(SyntaxKind::YamlListItem.into());
        self.eat(SyntaxKind::Whitespace);
        self.eat(SyntaxKind::Dash);
        if self.at(SyntaxKind::Whitespace) && self.peek_kind(1) != Some(SyntaxKind::Newline) {
            self.bump();
        }
        self.parse_yaml_value();
        while !self.at_end() && !self.at(SyntaxKind::Newline) {
            self.bump();
        }
        self.eat(SyntaxKind::Newline);
        self.builder.finish_node();
    }

    fn parse_yaml_value(&mut self) {
        self.builder.start_node(SyntaxKind::YamlValue.into());
        let mut in_quotes: Option<char> = None;
        loop {
            if self.at_end() || self.at(SyntaxKind::Newline) {
                break;
            }
            if in_quotes.is_none()
                && self.at(SyntaxKind::Whitespace)
                && matches!(
                    self.peek_kind(1),
                    Some(SyntaxKind::Newline | SyntaxKind::HeadingMarks) | None
                )
            {
                break;
            }
            if self.at(SyntaxKind::Quote) {
                let q = self.token_text(self.idx).chars().next();
                match (in_quotes, q) {
                    (None, Some(c)) => in_quotes = Some(c),
                    (Some(c), Some(d)) if c == d => in_quotes = None,
                    _ => {}
                }
            }
            self.bump();
        }
        self.builder.finish_node();
    }

    fn parse_body(&mut self) {
        self.builder.start_node(SyntaxKind::Body.into());
        while !self.at_end() {
            if self.at(SyntaxKind::Newline) {
                self.in_dialogue = false;
                self.bump();
                continue;
            }
            if self.looks_like_recipe_section() {
                self.in_dialogue = false;
                self.parse_simple_line(SyntaxKind::RecipeSection);
                continue;
            }
            if self.looks_like_heading() {
                self.in_dialogue = false;
                self.parse_simple_line(SyntaxKind::Heading);
                continue;
            }
            if self.looks_like_bullet() {
                self.in_dialogue = false;
                self.parse_simple_line(SyntaxKind::BulletItem);
                continue;
            }
            if self.looks_like_fountain_scene_heading() {
                self.in_dialogue = false;
                self.seen_fountain_scene = true;
                self.parse_simple_line(SyntaxKind::SceneHeading);
                continue;
            }
            if self.looks_like_fountain_transition() {
                self.in_dialogue = false;
                self.parse_simple_line(SyntaxKind::Transition);
                continue;
            }
            if self.in_dialogue && self.looks_like_fountain_parenthetical() {
                self.parse_simple_line(SyntaxKind::Parenthetical);
                continue;
            }
            if self.looks_like_fountain_character_cue() {
                self.in_dialogue = true;
                self.parse_simple_line(SyntaxKind::CharacterCue);
                continue;
            }
            if self.in_dialogue {
                self.parse_simple_line(SyntaxKind::Dialogue);
                continue;
            }
            if self.seen_fountain_scene {
                self.parse_simple_line(SyntaxKind::Action);
                continue;
            }
            self.parse_simple_line(SyntaxKind::Paragraph);
        }
        self.builder.finish_node();
    }

    fn skip_leading_ws_offset(&self) -> usize {
        if self.at(SyntaxKind::Whitespace) {
            1
        } else {
            0
        }
    }

    fn looks_like_heading(&self) -> bool {
        let i = self.skip_leading_ws_offset();
        self.peek_kind(i) == Some(SyntaxKind::HeadingMarks)
    }

    fn looks_like_bullet(&self) -> bool {
        let i = self.skip_leading_ws_offset();
        self.peek_kind(i) == Some(SyntaxKind::Dash)
            && self.peek_kind(i + 1) == Some(SyntaxKind::Whitespace)
    }

    fn looks_like_recipe_section(&self) -> bool {
        let i = self.skip_leading_ws_offset();
        if self.peek_kind(i) != Some(SyntaxKind::HeadingMarks) {
            return false;
        }
        let mut j = i + 1;
        if self.peek_kind(j) == Some(SyntaxKind::Whitespace) {
            j += 1;
        }
        let label = self.token_text(self.idx + j).to_ascii_lowercase();
        matches!(
            label.as_str(),
            "ingredients" | "instructions" | "directions" | "notes" | "yield" | "servings"
        )
    }

    fn peek_line(&self) -> &str {
        let Some(tok) = self.tokens.get(self.idx) else {
            return "";
        };
        let start = tok.start;
        let bytes = self.source.as_bytes();
        let mut end = start;
        while end < bytes.len() && bytes[end] != b'\n' && bytes[end] != b'\r' {
            end += 1;
        }
        &self.source[start..end]
    }

    fn peek_following_line(&self) -> Option<&str> {
        let line = self.peek_line();
        let start = self.tokens.get(self.idx)?.start + line.len();
        let rest = self.source.get(start..)?;
        let rest = rest
            .strip_prefix("\r\n")
            .or_else(|| rest.strip_prefix('\n'))
            .or_else(|| rest.strip_prefix('\r'))?;
        let end = rest
            .bytes()
            .position(|b| b == b'\n' || b == b'\r')
            .unwrap_or(rest.len());
        Some(&rest[..end])
    }

    fn looks_like_fountain_scene_heading(&self) -> bool {
        fountain_is_scene_heading(self.peek_line())
    }

    fn looks_like_fountain_transition(&self) -> bool {
        fountain_is_transition(self.peek_line())
    }

    fn looks_like_fountain_parenthetical(&self) -> bool {
        fountain_is_parenthetical(self.peek_line())
    }

    fn looks_like_fountain_character_cue(&self) -> bool {
        let line = self.peek_line();
        if !fountain_is_character_cue(line) {
            return false;
        }
        match self.peek_following_line() {
            Some(next) => !next.trim().is_empty(),
            None => false,
        }
    }

    fn token_text(&self, idx: usize) -> &str {
        self.tokens
            .get(idx)
            .map(|t| &self.source[t.start..t.start + t.len])
            .unwrap_or("")
    }

    fn parse_simple_line(&mut self, kind: SyntaxKind) {
        self.builder.start_node(kind.into());
        while !self.at_end() && !self.at(SyntaxKind::Newline) {
            self.bump();
        }
        self.eat(SyntaxKind::Newline);
        self.builder.finish_node();
    }
}

fn fountain_is_scene_heading(line: &str) -> bool {
    let trimmed = line.trim();
    if trimmed.is_empty() {
        return false;
    }
    let forced = trimmed.strip_prefix('.').unwrap_or(trimmed);
    if forced.len() == trimmed.len() {
        let upper = trimmed.to_ascii_uppercase();
        upper.starts_with("INT.")
            || upper.starts_with("EXT.")
            || upper.starts_with("EST.")
            || upper.starts_with("INT ")
            || upper.starts_with("EXT ")
            || upper.starts_with("EST ")
            || upper.starts_with("INT/")
            || upper.starts_with("EXT/")
            || upper.starts_with("I/E")
            || upper.starts_with("INT./EXT")
            || upper.starts_with("INT/EXT")
    } else {
        forced.chars().any(|c| c.is_ascii_alphabetic())
    }
}

fn fountain_is_transition(line: &str) -> bool {
    let trimmed = line.trim();
    if trimmed.is_empty() {
        return false;
    }
    if trimmed.starts_with('>') && !trimmed.ends_with('<') {
        return true;
    }
    let upper = trimmed.to_ascii_uppercase();
    upper.ends_with("TO:")
        || upper == "FADE OUT."
        || upper == "FADE OUT"
        || upper == "FADE IN:"
        || upper.starts_with("FADE IN")
        || upper.starts_with("FADE OUT")
}

fn fountain_is_parenthetical(line: &str) -> bool {
    let trimmed = line.trim();
    trimmed.starts_with('(') && trimmed.contains(')')
}

fn fountain_is_character_cue(line: &str) -> bool {
    let trimmed = line.trim();
    if trimmed.is_empty() {
        return false;
    }
    if fountain_is_scene_heading(trimmed) || fountain_is_transition(trimmed) {
        return false;
    }
    let cue = trimmed
        .strip_prefix('@')
        .unwrap_or(trimmed)
        .trim_end_matches('^')
        .trim();
    if cue.is_empty() {
        return false;
    }
    let mut letters = 0usize;
    for c in cue.chars() {
        if c.is_ascii_alphabetic() {
            if !c.is_ascii_uppercase() {
                return false;
            }
            letters += 1;
        } else if !(c.is_ascii_whitespace()
            || matches!(c, '.' | '\'' | '(' | ')' | '-' | '"' | ','))
        {
            return false;
        }
    }
    letters >= 1
}

/// Parse a note into a Rowan CST. Unknown constructs still consume tokens so
/// reconstruction stays bit-exact across Markdown, Outline, Recipe, and Fountain.
pub fn parse(source: &str) -> Parse {
    let tokens = tokenize(source);
    let mut parser = Parser {
        source,
        tokens,
        idx: 0,
        builder: GreenNodeBuilder::new(),
        errors: Vec::new(),
        in_dialogue: false,
        seen_fountain_scene: false,
    };
    parser.parse_root();
    Parse {
        green: parser.builder.finish(),
        errors: parser.errors,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn roundtrip_dual_scope_frontmatter() {
        let src = "---\n$pkm:\n  title: X\n$realm:\n  zone: dock\n---\nHello  \n";
        let parsed = parse(src);
        assert_eq!(parsed.to_source(), src);
        assert!(parsed.errors.is_empty());
    }

    #[test]
    fn fountain_round_trip() {
        let src = "INT. AIRLOCK - NIGHT\nVoss waits.  \nVOSS\n(quiet)\nSeal it.\nCUT TO:\n";
        let parsed = parse(src);
        assert_eq!(parsed.to_source(), src);
        let kinds: Vec<_> = parsed.syntax().descendants().map(|n| n.kind()).collect();
        assert!(kinds.contains(&SyntaxKind::SceneHeading));
        assert!(kinds.contains(&SyntaxKind::CharacterCue));
        assert!(kinds.contains(&SyntaxKind::Dialogue));
    }
}
