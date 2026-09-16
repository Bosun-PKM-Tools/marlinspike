//! Lossless unit and temperature conversion for `$recipe` documents.
//!
//! Ingredient quantities/units, frontmatter `temperature`, and temperatures
//! embedded in `$recipe.steps` are rewritten through
//! [`marlinspike_ast::apply_frontmatter_patch`] so comments, spacing, `$pkm`,
//! body markdown, and CRLF stay byte-exact where unchanged.

use marlinspike_ast::{apply_frontmatter_patch, parse, PatchError};
use serde_json::{json, Map, Value};
use thiserror::Error;

use crate::recipe::recipe_schema_from_root;

/// Target measurement system for recipe conversion.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum UnitSystem {
    Metric,
    Imperial,
}

impl UnitSystem {
    /// Parse `"metric"` / `"imperial"` (case-insensitive).
    pub fn parse(s: &str) -> Option<Self> {
        match s.trim().to_ascii_lowercase().as_str() {
            "metric" => Some(Self::Metric),
            "imperial" => Some(Self::Imperial),
            _ => None,
        }
    }
}

/// Errors raised while converting recipe units / temperatures.
#[derive(Debug, Error, Clone, PartialEq)]
pub enum ConvertError {
    #[error("document has no $recipe frontmatter block")]
    NoRecipe,
    #[error("unparseable quantity value: {0}")]
    UnparseableQuantity(String),
    #[error("unparseable temperature value: {0}")]
    UnparseableTemperature(String),
    #[error("arithmetic overflow while converting units")]
    ArithmeticOverflow,
    #[error(transparent)]
    Patch(#[from] PatchError),
}

/// Convert `$recipe` ingredient units and temperatures toward `target_system`.
///
/// Volumetric and mass pairs:
/// - mass: grams ↔ ounces
/// - volume: ml ↔ fluid oz / tbsp / cups / tsp
///
/// Temperatures in frontmatter and instruction steps convert °F ↔ °C.
pub fn convert_recipe_units(
    source: &str,
    target_system: UnitSystem,
) -> Result<String, ConvertError> {
    let parsed = parse(source);
    let schema =
        recipe_schema_from_root(&parsed.syntax()).ok_or(ConvertError::NoRecipe)?;

    let mut recipe = Map::new();

    if let Some(temp_raw) = schema.temperature.as_deref() {
        let converted = convert_temperature_token(temp_raw, target_system)?;
        if converted != temp_raw {
            recipe.insert("temperature".into(), json!(converted));
        }
    }

    let mut ingredients = Map::new();
    for (idx, ing) in schema.ingredients.iter().enumerate() {
        let (Some(qty_raw), Some(unit_raw)) = (ing.quantity.as_deref(), ing.unit.as_deref())
        else {
            continue;
        };
        let unit_inner = strip_yaml_quotes(unit_raw).trim();
        let Some(canonical) = classify_unit(unit_inner) else {
            // Leave tsp/pinch/etc. and unknown labels alone when not in the table.
            continue;
        };
        if canonical.system() == target_system {
            continue;
        }

        let qty_inner = strip_yaml_quotes(qty_raw);
        let value = parse_amount(qty_inner).map_err(|e| match e {
            ConvertError::UnparseableQuantity(_) => {
                ConvertError::UnparseableQuantity(qty_raw.to_string())
            }
            other => other,
        })?;
        let (new_value, new_unit) = convert_measure(value, canonical, target_system)?;
        let formatted = format_converted_amount(new_value, qty_inner);

        let mut fields = Map::new();
        fields.insert("quantity".into(), json!(formatted));
        fields.insert("unit".into(), json!(new_unit.label()));
        ingredients.insert(idx.to_string(), Value::Object(fields));
    }
    if !ingredients.is_empty() {
        recipe.insert("ingredients".into(), Value::Object(ingredients));
    }

    let mut steps = Map::new();
    for (idx, step) in schema.steps.iter().enumerate() {
        let rewritten = convert_temperatures_in_text(&step.text, target_system)?;
        if rewritten != step.text {
            steps.insert(idx.to_string(), json!(rewritten));
        }
    }
    if !steps.is_empty() {
        recipe.insert("steps".into(), Value::Object(steps));
    }

    if recipe.is_empty() {
        return Ok(source.to_string());
    }

    let patch = json!({ "$recipe": Value::Object(recipe) });
    Ok(apply_frontmatter_patch(source, &patch)?)
}

// --- units -----------------------------------------------------------------

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum CanonicalUnit {
    Gram,
    Ounce,
    Milliliter,
    FluidOunce,
    Tablespoon,
    Teaspoon,
    Cup,
}

impl CanonicalUnit {
    fn system(self) -> UnitSystem {
        match self {
            Self::Gram | Self::Milliliter => UnitSystem::Metric,
            Self::Ounce
            | Self::FluidOunce
            | Self::Tablespoon
            | Self::Teaspoon
            | Self::Cup => UnitSystem::Imperial,
        }
    }

    fn label(self) -> &'static str {
        match self {
            Self::Gram => "g",
            Self::Ounce => "oz",
            Self::Milliliter => "ml",
            Self::FluidOunce => "fl oz",
            Self::Tablespoon => "tbsp",
            Self::Teaspoon => "tsp",
            Self::Cup => "cup",
        }
    }

    fn is_mass(self) -> bool {
        matches!(self, Self::Gram | Self::Ounce)
    }
}

fn classify_unit(raw: &str) -> Option<CanonicalUnit> {
    let n = raw.trim().to_ascii_lowercase().replace('.', "");
    let n = n.replace('_', " ");
    match n.as_str() {
        "g" | "gram" | "grams" => Some(CanonicalUnit::Gram),
        "oz" | "ounce" | "ounces" => Some(CanonicalUnit::Ounce),
        "ml" | "milliliter" | "milliliters" | "millilitre" | "millilitres" => {
            Some(CanonicalUnit::Milliliter)
        }
        "fl oz" | "floz" | "fluid oz" | "fluid ounce" | "fluid ounces" => {
            Some(CanonicalUnit::FluidOunce)
        }
        "tbsp" | "tablespoon" | "tablespoons" | "tbs" => Some(CanonicalUnit::Tablespoon),
        "tsp" | "teaspoon" | "teaspoons" => Some(CanonicalUnit::Teaspoon),
        "cup" | "cups" => Some(CanonicalUnit::Cup),
        _ => None,
    }
}

/// US customary factors relative to grams / milliliters.
const OZ_TO_G: f64 = 28.349_523_125;
const CUP_TO_ML: f64 = 236.588_236_5;
const TBSP_TO_ML: f64 = 14.786_764_781_25;
const TSP_TO_ML: f64 = 4.928_921_593_75;
const FLOZ_TO_ML: f64 = 29.573_529_562_5;

fn finite_or_overflow(value: f64) -> Result<f64, ConvertError> {
    if value.is_finite() {
        Ok(value)
    } else {
        Err(ConvertError::ArithmeticOverflow)
    }
}

fn checked_mul(a: f64, b: f64) -> Result<f64, ConvertError> {
    finite_or_overflow(a * b)
}

fn checked_div(a: f64, b: f64) -> Result<f64, ConvertError> {
    if b == 0.0 {
        return Err(ConvertError::ArithmeticOverflow);
    }
    finite_or_overflow(a / b)
}

fn to_metric_base(value: f64, unit: CanonicalUnit) -> Result<(f64, bool), ConvertError> {
    let value = finite_or_overflow(value)?;
    match unit {
        CanonicalUnit::Gram => Ok((value, true)),
        CanonicalUnit::Ounce => Ok((checked_mul(value, OZ_TO_G)?, true)),
        CanonicalUnit::Milliliter => Ok((value, false)),
        CanonicalUnit::FluidOunce => Ok((checked_mul(value, FLOZ_TO_ML)?, false)),
        CanonicalUnit::Tablespoon => Ok((checked_mul(value, TBSP_TO_ML)?, false)),
        CanonicalUnit::Teaspoon => Ok((checked_mul(value, TSP_TO_ML)?, false)),
        CanonicalUnit::Cup => Ok((checked_mul(value, CUP_TO_ML)?, false)),
    }
}

fn convert_measure(
    value: f64,
    from: CanonicalUnit,
    target: UnitSystem,
) -> Result<(f64, CanonicalUnit), ConvertError> {
    if from.system() == target {
        return Ok((finite_or_overflow(value)?, from));
    }

    let (base, is_mass) = to_metric_base(value, from)?;
    match target {
        UnitSystem::Metric => {
            if is_mass {
                Ok((round_clean(base)?, CanonicalUnit::Gram))
            } else {
                Ok((round_clean(base)?, CanonicalUnit::Milliliter))
            }
        }
        UnitSystem::Imperial => {
            if is_mass || from.is_mass() {
                Ok((
                    round_clean(checked_div(base, OZ_TO_G)?)?,
                    CanonicalUnit::Ounce,
                ))
            } else {
                pick_imperial_volume(base)
            }
        }
    }
}

fn pick_imperial_volume(ml: f64) -> Result<(f64, CanonicalUnit), ConvertError> {
    // Prefer cups for larger volumes, then fl oz, tbsp, tsp.
    let cups = checked_div(ml, CUP_TO_ML)?;
    if cups >= 0.25 && is_near_nice(cups) {
        return Ok((round_clean(cups)?, CanonicalUnit::Cup));
    }
    let floz = checked_div(ml, FLOZ_TO_ML)?;
    if (floz >= 1.0 || cups < 0.2)
        && floz >= 0.5
        && (floz < 2.0 || !is_near_nice(cups))
    {
        return Ok((round_clean(floz)?, CanonicalUnit::FluidOunce));
    }
    let tbsp = checked_div(ml, TBSP_TO_ML)?;
    if (0.5..8.0).contains(&tbsp) {
        return Ok((round_clean(tbsp)?, CanonicalUnit::Tablespoon));
    }
    let tsp = checked_div(ml, TSP_TO_ML)?;
    Ok((round_clean(tsp)?, CanonicalUnit::Teaspoon))
}

fn is_near_nice(v: f64) -> bool {
    const NICE: &[f64] = &[
        0.25, 0.333_333, 1.0 / 3.0, 0.5, 0.666_667, 2.0 / 3.0, 0.75, 1.0, 1.5, 2.0, 2.5, 3.0,
        4.0,
    ];
    NICE.iter().any(|n| (v - n).abs() < 0.04)
}

fn round_clean(v: f64) -> Result<f64, ConvertError> {
    let v = finite_or_overflow(v)?;
    // Prefer whole numbers, then one decimal, else two.
    let as_int = v.round();
    if (v - as_int).abs() < 0.05 {
        return finite_or_overflow(as_int);
    }
    let one = finite_or_overflow((v * 10.0).round() / 10.0)?;
    if (v - one).abs() < 0.02 {
        return Ok(one);
    }
    finite_or_overflow((v * 100.0).round() / 100.0)
}

// --- temperatures ----------------------------------------------------------

fn convert_temperature_token(
    raw: &str,
    target: UnitSystem,
) -> Result<String, ConvertError> {
    let inner = strip_yaml_quotes(raw).trim();
    let Some((value, unit, style)) = parse_temperature(inner) else {
        return Err(ConvertError::UnparseableTemperature(raw.to_string()));
    };
    let value = finite_or_overflow(value)?;
    let current = match unit {
        TempUnit::F => UnitSystem::Imperial,
        TempUnit::C => UnitSystem::Metric,
    };
    if current == target {
        return Ok(inner.to_string());
    }
    let converted = match target {
        UnitSystem::Metric => finite_or_overflow((value - 32.0) * 5.0 / 9.0)?,
        UnitSystem::Imperial => finite_or_overflow(value * 9.0 / 5.0 + 32.0)?,
    };
    let rounded = finite_or_overflow(converted.round())?;
    Ok(format_temperature(rounded, target, style))
}

#[derive(Debug, Clone, Copy)]
enum TempUnit {
    F,
    C,
}

#[derive(Debug, Clone, Copy)]
enum TempStyle {
    Letter,      // 350F
    DegreeLetter, // 350°F
    SpacedLetter, // 350 F
}

fn parse_temperature(s: &str) -> Option<(f64, TempUnit, TempStyle)> {
    let trimmed = s.trim();
    let bytes = trimmed.as_bytes();
    let mut i = 0;
    if i < bytes.len() && (bytes[i] == b'+' || bytes[i] == b'-') {
        i += 1;
    }
    let start = i;
    while i < bytes.len() && bytes[i].is_ascii_digit() {
        i += 1;
    }
    if i == start {
        return None;
    }
    if i < bytes.len() && bytes[i] == b'.' {
        i += 1;
        let frac = i;
        while i < bytes.len() && bytes[i].is_ascii_digit() {
            i += 1;
        }
        if i == frac {
            return None;
        }
    }
    let value: f64 = trimmed[..i].parse().ok()?;
    let rest = trimmed[i..].trim_start();
    if rest.is_empty() {
        return None;
    }

    let (unit, style) = if rest.starts_with("°F") || rest.starts_with("°f") {
        (TempUnit::F, TempStyle::DegreeLetter)
    } else if rest.starts_with("°C") || rest.starts_with("°c") {
        (TempUnit::C, TempStyle::DegreeLetter)
    } else if rest.eq_ignore_ascii_case("F") {
        let spaced = trimmed[i..].starts_with(char::is_whitespace);
        (
            TempUnit::F,
            if spaced {
                TempStyle::SpacedLetter
            } else {
                TempStyle::Letter
            },
        )
    } else if rest.eq_ignore_ascii_case("C") {
        let spaced = trimmed[i..].starts_with(char::is_whitespace);
        (
            TempUnit::C,
            if spaced {
                TempStyle::SpacedLetter
            } else {
                TempStyle::Letter
            },
        )
    } else {
        return None;
    };
    Some((value, unit, style))
}

fn format_temperature(value: f64, system: UnitSystem, style: TempStyle) -> String {
    let n = if (value - value.round()).abs() < 1e-9 {
        format!("{}", value.round() as i64)
    } else {
        format!("{value:.1}")
    };
    let letter = match system {
        UnitSystem::Imperial => "F",
        UnitSystem::Metric => "C",
    };
    match style {
        TempStyle::Letter => format!("{n}{letter}"),
        TempStyle::DegreeLetter => format!("{n}°{letter}"),
        TempStyle::SpacedLetter => format!("{n} {letter}"),
    }
}

fn convert_temperatures_in_text(
    text: &str,
    target: UnitSystem,
) -> Result<String, ConvertError> {
    let mut out = String::with_capacity(text.len());
    let mut rest = text;
    while !rest.is_empty() {
        if let Some((start, end, token)) = find_temperature_span(rest) {
            out.push_str(&rest[..start]);
            let converted = convert_temperature_token(token, target)?;
            out.push_str(&converted);
            rest = &rest[end..];
        } else {
            out.push_str(rest);
            break;
        }
    }
    Ok(out)
}

fn find_temperature_span(s: &str) -> Option<(usize, usize, &str)> {
    let bytes = s.as_bytes();
    let mut i = 0;
    while i < bytes.len() {
        if bytes[i].is_ascii_digit() {
            let start = i;
            while i < bytes.len() && bytes[i].is_ascii_digit() {
                i += 1;
            }
            if i < bytes.len() && bytes[i] == b'.' {
                let j = i + 1;
                if j < bytes.len() && bytes[j].is_ascii_digit() {
                    i = j;
                    while i < bytes.len() && bytes[i].is_ascii_digit() {
                        i += 1;
                    }
                }
            }
            let after_num = i;
            // optional space
            let mut j = after_num;
            while j < bytes.len() && (bytes[j] == b' ' || bytes[j] == b'\t') {
                j += 1;
            }
            let suffix = &s[j..];
            let (unit_len, ok) = if suffix.starts_with("°F") || suffix.starts_with("°f") {
                ("°F".len(), true)
            } else if suffix.starts_with("°C") || suffix.starts_with("°c") {
                ("°C".len(), true)
            } else if suffix.starts_with('F') || suffix.starts_with('f') {
                // Require unit boundary (end or non-letter).
                let next = suffix.as_bytes().get(1).copied();
                (
                    1,
                    next.is_none_or(|c| !c.is_ascii_alphabetic()),
                )
            } else if suffix.starts_with('C') || suffix.starts_with('c') {
                let next = suffix.as_bytes().get(1).copied();
                (
                    1,
                    next.is_none_or(|c| !c.is_ascii_alphabetic()),
                )
            } else {
                (0, false)
            };
            if ok {
                let end = j + unit_len;
                return Some((start, end, &s[start..end]));
            }
            i = after_num;
            continue;
        }
        i += 1;
    }
    None
}

// --- amount parsing / formatting -------------------------------------------

fn strip_yaml_quotes(s: &str) -> &str {
    let bytes = s.as_bytes();
    if bytes.len() >= 2 {
        let first = bytes[0];
        let last = bytes[bytes.len() - 1];
        if (first == b'"' && last == b'"') || (first == b'\'' && last == b'\'') {
            return &s[1..s.len() - 1];
        }
    }
    s
}

fn parse_amount(raw: &str) -> Result<f64, ConvertError> {
    let trimmed = raw.trim();
    if trimmed.is_empty() {
        return Err(ConvertError::UnparseableQuantity(raw.to_string()));
    }

    // Mixed: `1 1/2` or `1-1/2`
    if let Some((whole, rest)) = split_mixed(trimmed) {
        let (n, d, after) = parse_fraction_prefix(rest)
            .map_err(|_| ConvertError::UnparseableQuantity(raw.to_string()))?;
        if !after.trim().is_empty() {
            return Err(ConvertError::UnparseableQuantity(raw.to_string()));
        }
        let sum = whole
            .checked_mul(d)
            .and_then(|v| v.checked_add(n))
            .ok_or(ConvertError::ArithmeticOverflow)?;
        return finite_or_overflow(sum as f64 / d as f64);
    }

    if let Ok((n, d, after)) = parse_fraction_prefix(trimmed) {
        if after.trim().is_empty() {
            return finite_or_overflow(n as f64 / d as f64);
        }
    }

    let (end, _) = scan_decimal(trimmed)
        .map_err(|_| ConvertError::UnparseableQuantity(raw.to_string()))?;
    if !trimmed[end..].trim().is_empty() {
        return Err(ConvertError::UnparseableQuantity(raw.to_string()));
    }
    let value: f64 = trimmed[..end]
        .parse()
        .map_err(|_| ConvertError::UnparseableQuantity(raw.to_string()))?;
    finite_or_overflow(value)
}

fn split_mixed(s: &str) -> Option<(i64, &str)> {
    let bytes = s.as_bytes();
    let mut i = 0;
    if i < bytes.len() && (bytes[i] == b'+' || bytes[i] == b'-') {
        i += 1;
    }
    let start = i;
    while i < bytes.len() && bytes[i].is_ascii_digit() {
        i += 1;
    }
    if i == start {
        return None;
    }
    let whole: i64 = s[..i].parse().ok()?;
    if i < bytes.len() && bytes[i] == b' ' {
        let rest = s[i + 1..].trim_start();
        if rest.contains('/') {
            return Some((whole, rest));
        }
    }
    if i < bytes.len() && bytes[i] == b'-' {
        let rest = &s[i + 1..];
        if rest.contains('/') {
            return Some((whole, rest));
        }
    }
    None
}

fn parse_fraction_prefix(s: &str) -> Result<(i64, i64, &str), ()> {
    let bytes = s.as_bytes();
    let mut i = 0;
    if i < bytes.len() && (bytes[i] == b'+' || bytes[i] == b'-') {
        i += 1;
    }
    let num_start = 0;
    while i < bytes.len() && bytes[i].is_ascii_digit() {
        i += 1;
    }
    if i == num_start || (i == 1 && (bytes[0] == b'+' || bytes[0] == b'-')) {
        return Err(());
    }
    if i >= bytes.len() || bytes[i] != b'/' {
        return Err(());
    }
    let num: i64 = s[..i].parse().map_err(|_| ())?;
    i += 1;
    let den_start = i;
    while i < bytes.len() && bytes[i].is_ascii_digit() {
        i += 1;
    }
    if i == den_start {
        return Err(());
    }
    let den: i64 = s[den_start..i].parse().map_err(|_| ())?;
    if den == 0 {
        return Err(());
    }
    Ok((num, den, &s[i..]))
}

fn scan_decimal(s: &str) -> Result<(usize, usize), ()> {
    let bytes = s.as_bytes();
    let mut i = 0;
    if i < bytes.len() && (bytes[i] == b'+' || bytes[i] == b'-') {
        i += 1;
    }
    let int_start = i;
    while i < bytes.len() && bytes[i].is_ascii_digit() {
        i += 1;
    }
    if i == int_start {
        return Err(());
    }
    let mut places = 0usize;
    if i < bytes.len() && bytes[i] == b'.' {
        i += 1;
        let frac_start = i;
        while i < bytes.len() && bytes[i].is_ascii_digit() {
            i += 1;
        }
        if i == frac_start {
            return Err(());
        }
        places = i - frac_start;
    }
    Ok((i, places))
}

fn format_converted_amount(value: f64, original: &str) -> String {
    // Prefer retaining fraction style when the converted value is a friendly dyadic.
    let prefer_fraction = original.contains('/');
    if prefer_fraction {
        if let Some(frac) = approx_friendly_fraction(value) {
            return frac;
        }
    }
    if (value - value.round()).abs() < 1e-9 {
        return format!("{}", value.round() as i64);
    }
    // One or two decimal places, strip trailing zeros.
    let mut s = format!("{value:.2}");
    while s.contains('.') && s.ends_with('0') {
        s.pop();
    }
    if s.ends_with('.') {
        s.pop();
    }
    s
}

fn approx_friendly_fraction(value: f64) -> Option<String> {
    const DENS: &[i64] = &[2, 3, 4, 8];
    for &den in DENS {
        let num = (value * den as f64).round() as i64;
        if ((num as f64 / den as f64) - value).abs() < 0.02 {
            if num == 0 {
                return Some("0".into());
            }
            if num % den == 0 {
                return Some((num / den).to_string());
            }
            if num.abs() > den {
                let whole = num / den;
                let rem = num % den;
                let g = gcd(rem.abs(), den);
                return Some(format!("{whole} {}/{}", rem / g, den / g));
            }
            let g = gcd(num.abs(), den);
            return Some(format!("{}/{}", num / g, den / g));
        }
    }
    None
}

fn gcd(mut a: i64, mut b: i64) -> i64 {
    while b != 0 {
        let t = b;
        b = a % b;
        a = t;
    }
    a
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn converts_imperial_volume_and_mass_to_metric() {
        let src = "---\n$pkm:\n  title: Chili\n# comment\n$recipe:\n  temperature: 350F\n  ingredients:\n    - quantity: \"1\"\n      unit: cup\n      name: stock\n    - quantity: \"2\"\n      unit: oz\n      name: cheese\n    - quantity: \"1\"\n      unit: tbsp\n      name: oil\n  steps:\n    - Bake at 350°F until thick.\n---\nBody  \n";
        let out = convert_recipe_units(src, UnitSystem::Metric).unwrap();
        assert!(out.contains("temperature: 177C"));
        assert!(out.contains("unit: ml"));
        assert!(out.contains("unit: g"));
        assert!(out.contains("Bake at 177°C until thick."));
        assert!(out.contains("# comment"));
        assert!(out.ends_with("Body  \n"));
        assert!(out.contains("title: Chili"));
    }

    #[test]
    fn converts_metric_back_to_imperial_temps() {
        let src = "---\n$recipe:\n  temperature: 180C\n  ingredients:\n    - quantity: \"100\"\n      unit: g\n      name: flour\n    - quantity: \"30\"\n      unit: ml\n      name: milk\n  steps:\n    - Heat to 180C.\n---\n";
        let out = convert_recipe_units(src, UnitSystem::Imperial).unwrap();
        assert!(out.contains("temperature: 356F"));
        assert!(out.contains("unit: oz"));
        assert!(out.contains("Heat to 356F."));
    }

    #[test]
    fn rejects_missing_recipe() {
        let src = "---\n$pkm:\n  title: X\n---\n";
        assert_eq!(
            convert_recipe_units(src, UnitSystem::Metric).unwrap_err(),
            ConvertError::NoRecipe
        );
    }
}
