use rowan::GreenNodeBuilder;

use crate::kind::{SyntaxKind, SyntaxNode};
use crate::lexer::{tokenize, Token};

/// Ceiling for YAML mapping/list nesting and Markdown list/blockquote nesting.
///
/// Real notes stay far below this; the bound exists to prevent stack/memory
/// exhaustion from malicious deeply nested frontmatter or body markup.
pub const MAX_NESTING_DEPTH: usize = 64;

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
    /// Indent stack of frontmatter mapping keys (tracks `$recipe` / lists).
    yaml_key_stack: Vec<(usize, String)>,
    /// Next list index under the current parent path.
    yaml_list_index: usize,
    /// Indent stack for Markdown body list nesting (bullet depth).
    body_indent_stack: Vec<usize>,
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
        self.yaml_key_stack.clear();
        self.yaml_list_index = 0;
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

    fn pop_yaml_stack_to(&mut self, indent: usize) {
        while self
            .yaml_key_stack
            .last()
            .is_some_and(|(parent_indent, _)| *parent_indent >= indent)
        {
            self.yaml_key_stack.pop();
        }
    }

    fn push_yaml_key(&mut self, indent: usize, key: String) {
        if self.yaml_key_stack.len() >= MAX_NESTING_DEPTH {
            self.errors.push(format!(
                "YAML nesting exceeds maximum depth of {MAX_NESTING_DEPTH}"
            ));
            return;
        }
        self.yaml_key_stack.push((indent, key));
    }

    fn nesting_depth_error(&mut self, kind: &str) {
        self.errors.push(format!(
            "{kind} nesting exceeds maximum depth of {MAX_NESTING_DEPTH}"
        ));
    }

    fn track_body_list_indent(&mut self, indent: usize) {
        while self
            .body_indent_stack
            .last()
            .is_some_and(|&parent| parent >= indent)
        {
            self.body_indent_stack.pop();
        }
        if self.body_indent_stack.len() >= MAX_NESTING_DEPTH {
            self.nesting_depth_error("list");
            return;
        }
        self.body_indent_stack.push(indent);
    }

    fn clear_body_list_nesting(&mut self) {
        self.body_indent_stack.clear();
    }

    fn in_recipe_scope(&self) -> bool {
        self.yaml_key_stack
            .iter()
            .any(|(_, key)| key == "$recipe")
    }

    fn in_nutrition_scope(&self) -> bool {
        self.yaml_key_stack
            .iter()
            .any(|(_, key)| key == "$nutrition")
    }

    fn under_recipe_key(&self, name: &str) -> bool {
        self.in_recipe_scope()
            && self
                .yaml_key_stack
                .last()
                .is_some_and(|(_, key)| key == name)
    }

    fn recipe_attr_kind(key: &str) -> Option<SyntaxKind> {
        match key {
            "yield" => Some(SyntaxKind::RecipeYield),
            "prep_time" => Some(SyntaxKind::RecipePrepTime),
            "cook_time" => Some(SyntaxKind::RecipeCookTime),
            "temperature" => Some(SyntaxKind::RecipeTemperature),
            "ingredients" => Some(SyntaxKind::IngredientList),
            "steps" => Some(SyntaxKind::StepList),
            _ => None,
        }
    }

    fn nutrition_attr_kind(key: &str) -> Option<SyntaxKind> {
        match key {
            "protein" => Some(SyntaxKind::NutritionProtein),
            "carbs" | "carbohydrates" => Some(SyntaxKind::NutritionCarbs),
            "fat" => Some(SyntaxKind::NutritionFat),
            "calories" | "kcal" => Some(SyntaxKind::NutritionCalories),
            "fiber" => Some(SyntaxKind::NutritionFiber),
            "servings" => Some(SyntaxKind::NutritionServings),
            _ => None,
        }
    }

    fn ingredient_field_kind(key: &str) -> Option<SyntaxKind> {
        match key {
            "quantity" => Some(SyntaxKind::IngredientQuantity),
            "unit" => Some(SyntaxKind::IngredientUnit),
            "name" => Some(SyntaxKind::IngredientName),
            _ => None,
        }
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
        let indent = if self.at(SyntaxKind::Whitespace) {
            self.token_text(self.idx).chars().count()
        } else {
            0
        };
        self.pop_yaml_stack_to(indent);

        let key_preview = {
            let mut i = 0;
            if self.at(SyntaxKind::Whitespace) {
                i = 1;
            }
            if self.peek_kind(i) == Some(SyntaxKind::Ident) {
                self.token_text(self.idx + i).to_string()
            } else {
                String::new()
            }
        };

        let wrapper = if key_preview == "$recipe" {
            Some(SyntaxKind::RecipeBlock)
        } else if key_preview == "$nutrition" {
            Some(SyntaxKind::NutritionBlock)
        } else if self.in_recipe_scope() {
            // Nested fields under a list index (`0`, `1`, …) are ingredient attrs.
            let under_index = self
                .yaml_key_stack
                .last()
                .is_some_and(|(_, k)| !k.is_empty() && k.chars().all(|c| c.is_ascii_digit()));
            if under_index {
                Self::ingredient_field_kind(&key_preview)
            } else {
                Self::recipe_attr_kind(&key_preview)
            }
        } else if self.in_nutrition_scope() {
            Self::nutrition_attr_kind(&key_preview)
        } else {
            None
        };

        if let Some(kind) = wrapper {
            self.builder.start_node(kind.into());
        }
        self.builder.start_node(SyntaxKind::YamlLine.into());
        self.eat(SyntaxKind::Whitespace);
        self.builder.start_node(SyntaxKind::YamlKey.into());
        let mut key = String::new();
        if self.at(SyntaxKind::Ident) {
            key = self.token_text(self.idx).to_string();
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
        if wrapper.is_some() {
            self.builder.finish_node();
        }

        if !key.is_empty() {
            let under_index = self
                .yaml_key_stack
                .last()
                .is_some_and(|(_, k)| !k.is_empty() && k.chars().all(|c| c.is_ascii_digit()));
            self.push_yaml_key(indent, key);
            if !under_index {
                self.yaml_list_index = 0;
            }
        }
    }

    fn parse_yaml_list_item(&mut self) {
        let indent = if self.at(SyntaxKind::Whitespace) {
            self.token_text(self.idx).chars().count()
        } else {
            0
        };
        self.pop_yaml_stack_to(indent);

        let mapping_entry = {
            let mut i = 0;
            if self.at(SyntaxKind::Whitespace) {
                i = 1;
            }
            // `-` then optional whitespace then Ident Colon
            if self.peek_kind(i) == Some(SyntaxKind::Dash) {
                i += 1;
                if self.peek_kind(i) == Some(SyntaxKind::Whitespace) {
                    i += 1;
                }
                self.peek_kind(i) == Some(SyntaxKind::Ident)
                    && self.peek_kind(i + 1) == Some(SyntaxKind::Colon)
            } else {
                false
            }
        };

        let item_kind = if self.under_recipe_key("ingredients") {
            SyntaxKind::IngredientItem
        } else if self.under_recipe_key("steps") {
            SyntaxKind::StepItem
        } else {
            SyntaxKind::YamlListItem
        };

        let index = self.yaml_list_index;
        self.yaml_list_index += 1;

        self.builder.start_node(item_kind.into());
        self.eat(SyntaxKind::Whitespace);
        self.eat(SyntaxKind::Dash);
        if self.at(SyntaxKind::Whitespace) && self.peek_kind(1) != Some(SyntaxKind::Newline) {
            self.bump();
        }

        if mapping_entry {
            let field_key = self.token_text(self.idx).to_string();
            let field_wrapper = if item_kind == SyntaxKind::IngredientItem {
                Self::ingredient_field_kind(&field_key)
            } else {
                None
            };
            if let Some(kind) = field_wrapper {
                self.builder.start_node(kind.into());
            }
            self.builder.start_node(SyntaxKind::YamlKey.into());
            self.bump();
            self.builder.finish_node();
            self.eat(SyntaxKind::Colon);
            if self.at(SyntaxKind::Whitespace) && self.peek_kind(1) != Some(SyntaxKind::Newline) {
                self.bump();
            }
            self.parse_yaml_value();
            if field_wrapper.is_some() {
                self.builder.finish_node();
            }
            // Mapping list entries introduce an index segment so nested fields
            // (`unit`, `name`) resolve under `$recipe.ingredients.N.*`.
            self.push_yaml_key(indent, index.to_string());
            // Keep `yaml_list_index` for sibling items under the same parent.
        } else {
            self.parse_yaml_value();
        }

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
            if self.looks_like_blockquote() {
                self.in_dialogue = false;
                self.clear_body_list_nesting();
                let depth = self.blockquote_mark_depth();
                if depth > MAX_NESTING_DEPTH {
                    self.nesting_depth_error("blockquote");
                }
                self.parse_simple_line(SyntaxKind::Paragraph);
                continue;
            }
            if self.looks_like_nutrition_section() {
                self.in_dialogue = false;
                self.clear_body_list_nesting();
                self.parse_simple_line(SyntaxKind::NutritionSection);
                continue;
            }
            if self.looks_like_recipe_section() {
                self.in_dialogue = false;
                self.clear_body_list_nesting();
                self.parse_simple_line(SyntaxKind::RecipeSection);
                continue;
            }
            if self.looks_like_heading() {
                self.in_dialogue = false;
                self.clear_body_list_nesting();
                self.parse_simple_line(SyntaxKind::Heading);
                continue;
            }
            if self.looks_like_bullet() {
                self.in_dialogue = false;
                let indent = if self.at(SyntaxKind::Whitespace) {
                    self.token_text(self.idx).chars().count()
                } else {
                    0
                };
                self.track_body_list_indent(indent);
                self.parse_simple_line(SyntaxKind::BulletItem);
                continue;
            }
            if self.looks_like_transclusion() {
                self.in_dialogue = false;
                self.clear_body_list_nesting();
                self.parse_transclusion_line();
                continue;
            }
            if self.looks_like_fountain_scene_heading() {
                self.in_dialogue = false;
                self.clear_body_list_nesting();
                self.seen_fountain_scene = true;
                self.parse_simple_line(SyntaxKind::SceneHeading);
                continue;
            }
            if self.looks_like_fountain_transition() {
                self.in_dialogue = false;
                self.clear_body_list_nesting();
                self.parse_simple_line(SyntaxKind::Transition);
                continue;
            }
            if self.in_dialogue && self.looks_like_fountain_parenthetical() {
                self.parse_simple_line(SyntaxKind::Parenthetical);
                continue;
            }
            if self.looks_like_fountain_character_cue() {
                self.in_dialogue = true;
                self.clear_body_list_nesting();
                self.parse_simple_line(SyntaxKind::CharacterCue);
                continue;
            }
            if self.in_dialogue {
                self.parse_simple_line(SyntaxKind::Dialogue);
                continue;
            }
            if self.seen_fountain_scene {
                self.clear_body_list_nesting();
                self.parse_simple_line(SyntaxKind::Action);
                continue;
            }
            self.clear_body_list_nesting();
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

    fn looks_like_blockquote(&self) -> bool {
        let i = self.skip_leading_ws_offset();
        self.peek_kind(i) == Some(SyntaxKind::BlockquoteMark)
    }

    fn blockquote_mark_depth(&self) -> usize {
        let mut i = self.skip_leading_ws_offset();
        let mut depth = 0usize;
        while self.peek_kind(i) == Some(SyntaxKind::BlockquoteMark) {
            depth = depth.saturating_add(1);
            i += 1;
            if self.peek_kind(i) == Some(SyntaxKind::Whitespace) {
                i += 1;
            }
        }
        depth
    }

    fn looks_like_bullet(&self) -> bool {
        let i = self.skip_leading_ws_offset();
        match self.peek_kind(i) {
            Some(SyntaxKind::Dash) => self.peek_kind(i + 1) == Some(SyntaxKind::Whitespace),
            Some(SyntaxKind::Asterisk) => {
                self.peek_kind(i + 1) == Some(SyntaxKind::Whitespace)
                    && self.peek_kind(i + 2).is_some_and(SyntaxKind::is_task)
            }
            _ => false,
        }
    }

    fn looks_like_transclusion(&self) -> bool {
        let mut i = self.skip_leading_ws_offset();
        if self.peek_kind(i) != Some(SyntaxKind::MacroFence) {
            return false;
        }
        i += 1;
        if self.peek_kind(i) != Some(SyntaxKind::Ident) {
            return false;
        }
        i += 1;
        if self.peek_kind(i) != Some(SyntaxKind::Colon) {
            return false;
        }
        i += 1;
        if self.peek_kind(i) != Some(SyntaxKind::Ident) {
            return false;
        }
        i += 1;
        if self.peek_kind(i) != Some(SyntaxKind::LBracket) {
            return false;
        }
        i += 1;
        while let Some(kind) = self.peek_kind(i) {
            if kind == SyntaxKind::Newline {
                return false;
            }
            if kind == SyntaxKind::RBracket
                && self.peek_kind(i + 1) == Some(SyntaxKind::MacroFence)
            {
                return true;
            }
            i += 1;
        }
        false
    }

    fn parse_transclusion_line(&mut self) {
        self.builder
            .start_node(SyntaxKind::MacroBlock.into());
        self.eat(SyntaxKind::Whitespace);
        self.eat(SyntaxKind::MacroFence);
        self.builder
            .start_node(SyntaxKind::MacroRealmIdent.into());
        if self.at(SyntaxKind::Ident) {
            self.bump();
        } else {
            self.errors.push("expected transclusion realm".into());
        }
        self.builder.finish_node();
        self.eat(SyntaxKind::Colon);
        self.builder
            .start_node(SyntaxKind::MacroSelector.into());
        if self.at(SyntaxKind::Ident) {
            self.bump();
        } else {
            self.errors.push("expected transclusion selector".into());
        }
        self.builder.finish_node();
        self.eat(SyntaxKind::LBracket);
        self.builder
            .start_node(SyntaxKind::MacroArgument.into());
        while !self.at_end()
            && !self.at(SyntaxKind::RBracket)
            && !self.at(SyntaxKind::Newline)
        {
            self.bump();
        }
        self.builder.finish_node();
        self.eat(SyntaxKind::RBracket);
        self.eat(SyntaxKind::MacroFence);
        while !self.at_end() && !self.at(SyntaxKind::Newline) {
            self.bump();
        }
        self.eat(SyntaxKind::Newline);
        self.builder.finish_node();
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

    fn looks_like_nutrition_section(&self) -> bool {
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
            "nutrition" | "macros" | "macronutrients" | "nutritionfacts"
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
        yaml_key_stack: Vec::new(),
        yaml_list_index: 0,
        body_indent_stack: Vec::new(),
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

    #[test]
    fn task_checkboxes_round_trip_inside_bullets() {
        let src = "- [ ] pending @due(2026-09-16) [[Harbor]]\n\t- [/] tab-child\n    - [x] space-child\n* [X] star\n        - [-] dropped\n            - [!] blocked\n";
        let parsed = parse(src);
        assert_eq!(parsed.to_source(), src);
        let tokens: Vec<_> = parsed
            .syntax()
            .descendants_with_tokens()
            .filter_map(|el| el.into_token())
            .filter(|t| t.kind().is_task())
            .map(|t| (t.kind(), t.text().to_string()))
            .collect();
        assert_eq!(
            tokens,
            vec![
                (SyntaxKind::TaskUnchecked, "[ ]".into()),
                (SyntaxKind::TaskInProgress, "[/]".into()),
                (SyntaxKind::TaskCompleted, "[x]".into()),
                (SyntaxKind::TaskCompleted, "[X]".into()),
                (SyntaxKind::TaskCancelled, "[-]".into()),
                (SyntaxKind::TaskBlocked, "[!]".into()),
            ]
        );
        assert!(parsed
            .syntax()
            .descendants()
            .any(|n| n.kind() == SyntaxKind::BulletItem));
    }

    #[test]
    fn transclusion_block_round_trips_with_trivia() {
        let src = "Keep  \n\t:::logbook:agenda[2026-09-16]:::\nAfter\n";
        let parsed = parse(src);
        assert_eq!(parsed.to_source(), src);
        let blocks: Vec<_> = parsed
            .syntax()
            .descendants()
            .filter(|n| n.kind() == SyntaxKind::MacroBlock)
            .collect();
        assert_eq!(blocks.len(), 1);
        let realm = parsed
            .syntax()
            .descendants()
            .find(|n| n.kind() == SyntaxKind::MacroRealmIdent)
            .map(|n| n.text().to_string());
        let selector = parsed
            .syntax()
            .descendants()
            .find(|n| n.kind() == SyntaxKind::MacroSelector)
            .map(|n| n.text().to_string());
        let options = parsed
            .syntax()
            .descendants()
            .find(|n| n.kind() == SyntaxKind::MacroArgument)
            .map(|n| n.text().to_string());
        assert_eq!(realm.as_deref(), Some("logbook"));
        assert_eq!(selector.as_deref(), Some("agenda"));
        assert_eq!(options.as_deref(), Some("2026-09-16"));
    }

    #[test]
    fn macro_cst_children_are_structural_not_opaque() {
        let src = ":::lore:excerpt[ch-3]:::\n";
        let parsed = parse(src);
        assert_eq!(parsed.to_source(), src);
        let block = parsed
            .syntax()
            .descendants()
            .find(|n| n.kind() == SyntaxKind::MacroBlock)
            .expect("MacroBlock");
        let child_kinds: Vec<_> = block.children_with_tokens().map(|el| el.kind()).collect();
        assert!(child_kinds.contains(&SyntaxKind::MacroFence));
        assert!(child_kinds.contains(&SyntaxKind::MacroRealmIdent));
        assert!(child_kinds.contains(&SyntaxKind::MacroSelector));
        assert!(child_kinds.contains(&SyntaxKind::MacroArgument));
        assert_eq!(
            child_kinds
                .iter()
                .filter(|k| **k == SyntaxKind::MacroFence)
                .count(),
            2
        );
    }

    #[test]
    fn deeply_nested_yaml_reports_depth_error() {
        let mut src = String::from("---\n");
        for i in 0..(MAX_NESTING_DEPTH + 8) {
            src.push_str(&format!("{:width$}k{i}:\n", "", width = i * 2));
        }
        src.push_str("---\n");
        let parsed = parse(&src);
        assert_eq!(parsed.to_source(), src);
        assert!(
            parsed
                .errors
                .iter()
                .any(|e| e.contains("maximum depth")),
            "expected nesting depth error, got {:?}",
            parsed.errors
        );
    }
}
