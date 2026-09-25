use std::fmt;

/// Concrete syntax kinds for Marlinspike notes (frontmatter + multi-dialect body).
///
/// Dual-scope frontmatter (`$pkm` + realm blocks such as `$realm` / `$lore` /
/// `$recipe` / `$nutrition`) is represented as ordinary YAML lines; `$`-prefixed
/// idents are first-class tokens. Recipe list entries use dedicated
/// ingredient/step nodes; nutrition macros use dedicated field wrappers.
/// Trice checklist prefixes lex as five dedicated task tokens (`[ ]`, `[/]`,
/// `[x]`/`[X]`, `[-]`, `[!]`). Dynamic transclusion macros use
/// `:::realm:selector[arg]:::` with `MacroFence` and a `MacroBlock` node.
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Hash)]
#[repr(u16)]
pub enum SyntaxKind {
    // Tokens
    Whitespace = 0,
    Newline,
    Text,
    Fence,
    HeadingMarks,
    Colon,
    Dash,
    Asterisk,
    Ident,
    Number,
    Quote,
    BlockquoteMark,
    /// Trice pending checkbox: `[ ]` (Realm mandate `TODO_BOX`).
    TaskUnchecked,
    /// Trice in-flight checkbox: `[/]` (Realm mandate `IN_PROGRESS_BOX`).
    TaskInProgress,
    /// Trice done checkbox: `[x]` or `[X]` (Realm mandate `DONE_BOX`).
    TaskCompleted,
    /// Trice dropped checkbox: `[-]` (Realm mandate `BLOCKED_BOX`).
    TaskCancelled,
    /// Trice impeded checkbox: `[!]` (Realm mandate `CRITICAL_BOX`).
    TaskBlocked,
    /// Transclusion macro fence: `:::`.
    MacroFence,
    LBracket,
    RBracket,
    // Nodes
    Root,
    Frontmatter,
    FrontmatterBody,
    YamlLine,
    YamlListItem,
    YamlComment,
    YamlKey,
    YamlValue,
    Body,
    Heading,
    BulletItem,
    Paragraph,
    // Fountain
    SceneHeading,
    CharacterCue,
    Dialogue,
    Parenthetical,
    Transition,
    Action,
    // Recipe dialect (frontmatter + body)
    RecipeSection,
    RecipeBlock,
    IngredientList,
    IngredientItem,
    IngredientQuantity,
    IngredientUnit,
    IngredientName,
    StepList,
    StepItem,
    RecipeYield,
    RecipePrepTime,
    RecipeCookTime,
    RecipeTemperature,
    // Nutrition dialect (frontmatter + body macro summary)
    NutritionSection,
    NutritionBlock,
    NutritionProtein,
    NutritionCarbs,
    NutritionFat,
    NutritionCalories,
    NutritionFiber,
    NutritionServings,
    /// `:::realm:selector[arg]:::` block (leading indent/newline stay trivia).
    MacroBlock,
    /// Realm ident inside a macro block.
    MacroRealmIdent,
    /// Selector ident inside a macro block.
    MacroSelector,
    /// Bracketed argument text inside a macro block.
    MacroArgument,
    Error,
}

impl SyntaxKind {
    /// True for whitespace and newlines retained in the CST (never dropped).
    pub fn is_trivia(self) -> bool {
        matches!(self, Self::Whitespace | Self::Newline)
    }

    /// True for composite nodes (`Root` and later discriminants), not tokens.
    pub fn is_node(self) -> bool {
        (self as u16) >= Self::Root as u16
    }

    /// True for the five Trice checklist bracket tokens.
    pub fn is_task(self) -> bool {
        matches!(
            self,
            Self::TaskUnchecked
                | Self::TaskInProgress
                | Self::TaskCompleted
                | Self::TaskCancelled
                | Self::TaskBlocked
        )
    }

    // Realm 03 mandate aliases (glyph → existing Rowan token).
    /// `[ ]` — alias for [`Self::TaskUnchecked`].
    pub const TODO_BOX: Self = Self::TaskUnchecked;
    /// `[x]` / `[X]` — alias for [`Self::TaskCompleted`].
    pub const DONE_BOX: Self = Self::TaskCompleted;
    /// `[/]` — alias for [`Self::TaskInProgress`].
    pub const IN_PROGRESS_BOX: Self = Self::TaskInProgress;
    /// `[-]` — alias for [`Self::TaskCancelled`].
    pub const BLOCKED_BOX: Self = Self::TaskCancelled;
    /// `[!]` — alias for [`Self::TaskBlocked`].
    pub const CRITICAL_BOX: Self = Self::TaskBlocked;
}

impl From<SyntaxKind> for rowan::SyntaxKind {
    fn from(kind: SyntaxKind) -> Self {
        Self(kind as u16)
    }
}

impl fmt::Display for SyntaxKind {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{self:?}")
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub enum MarlinspikeLanguage {}

impl rowan::Language for MarlinspikeLanguage {
    type Kind = SyntaxKind;

    fn kind_from_raw(raw: rowan::SyntaxKind) -> Self::Kind {
        assert!(raw.0 <= SyntaxKind::Error as u16);
        // Discriminants are contiguous from 0.
        unsafe { std::mem::transmute::<u16, SyntaxKind>(raw.0) }
    }

    fn kind_to_raw(kind: Self::Kind) -> rowan::SyntaxKind {
        kind.into()
    }
}

pub type SyntaxNode = rowan::SyntaxNode<MarlinspikeLanguage>;
pub type SyntaxToken = rowan::SyntaxToken<MarlinspikeLanguage>;
pub type SyntaxElement = rowan::SyntaxElement<MarlinspikeLanguage>;
