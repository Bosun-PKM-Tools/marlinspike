//! Arithmetic scaling of `$recipe.yield` and ingredient quantities.
//!
//! Values are rewritten through [`marlinspike_ast::apply_frontmatter_patch`] so
//! comments, spacing, units, and non-recipe text stay byte-exact.

use marlinspike_ast::{apply_frontmatter_patch, parse, PatchError};
use serde_json::{json, Map, Value};
use thiserror::Error;

use crate::recipe::recipe_schema_from_root;

/// Absolute scale-factor ceiling (exclusive of overflow checks).
///
/// Keeps yield/quantity multiplications within a practical cooking range and
/// rejects DoS-style factors such as `1e15`.
pub const MAX_SCALE_FACTOR: f64 = 1_000_000.0;

/// Errors raised while scaling a recipe document.
#[derive(Debug, Error, Clone, PartialEq)]
pub enum ScaleError {
    #[error("scale factor must be a finite positive number within allowed range")]
    InvalidFactor,
    #[error("document has no $recipe frontmatter block")]
    NoRecipe,
    #[error("unparseable quantity value: {0}")]
    UnparseableQuantity(String),
    #[error("unparseable yield value: {0}")]
    UnparseableYield(String),
    #[error("arithmetic overflow while scaling amounts")]
    ArithmeticOverflow,
    #[error(transparent)]
    Patch(#[from] PatchError),
}

/// Internal amount-scale failures shared with nutrition scaling.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(crate) enum AmountError {
    Unparseable,
    Overflow,
}

/// Scale `$recipe.yield` and every ingredient `quantity` by `factor`.
///
/// Fraction / mixed / decimal formatting is preserved when sensible. Units and
/// trivia outside the numeric token are left untouched via surgical CST patches.
pub fn scale_recipe_yield(source: &str, factor: f64) -> Result<String, ScaleError> {
    if !factor.is_finite() || factor <= 0.0 || factor > MAX_SCALE_FACTOR {
        return Err(ScaleError::InvalidFactor);
    }

    let parsed = parse(source);
    let schema =
        recipe_schema_from_root(&parsed.syntax()).ok_or(ScaleError::NoRecipe)?;

    let mut recipe = Map::new();

    if let Some(yield_raw) = schema.yield_amount.as_deref() {
        let scaled = scale_labeled_amount(yield_raw, factor).map_err(|e| match e {
            AmountError::Overflow => ScaleError::ArithmeticOverflow,
            AmountError::Unparseable => ScaleError::UnparseableYield(yield_raw.to_string()),
        })?;
        recipe.insert("yield".into(), json!(scaled));
    }

    let mut ingredients = Map::new();
    for (idx, ing) in schema.ingredients.iter().enumerate() {
        let Some(qty_raw) = ing.quantity.as_deref() else {
            continue;
        };
        let inner = strip_yaml_quotes(qty_raw);
        let scaled = scale_quantity_text(inner, factor).map_err(|e| match e {
            AmountError::Overflow => ScaleError::ArithmeticOverflow,
            AmountError::Unparseable => ScaleError::UnparseableQuantity(qty_raw.to_string()),
        })?;
        let mut fields = Map::new();
        fields.insert("quantity".into(), json!(scaled));
        ingredients.insert(idx.to_string(), Value::Object(fields));
    }
    if !ingredients.is_empty() {
        recipe.insert("ingredients".into(), Value::Object(ingredients));
    }

    if recipe.is_empty() {
        return Ok(source.to_string());
    }

    let patch = json!({ "$recipe": Value::Object(recipe) });
    Ok(apply_frontmatter_patch(source, &patch)?)
}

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

/// Scale a labeled amount string (`"1/2"`, `4 servings`, `12g`) by `factor`,
/// preserving fraction / mixed / decimal style and any unit suffix.
pub(crate) fn scale_amount_preserving_suffix(
    raw: &str,
    factor: f64,
) -> Result<String, AmountError> {
    scale_labeled_amount(raw, factor)
}

fn scale_labeled_amount(raw: &str, factor: f64) -> Result<String, AmountError> {
    let inner = strip_yaml_quotes(raw);
    let (num, suffix) = split_leading_amount(inner)?;
    let scaled = scale_parsed(&num, factor)?;
    let formatted = format_amount(&scaled);
    if suffix.is_empty() {
        Ok(formatted)
    } else {
        Ok(format!("{formatted}{suffix}"))
    }
}

fn scale_quantity_text(raw: &str, factor: f64) -> Result<String, AmountError> {
    let (num, suffix) = split_leading_amount(raw)?;
    let scaled = scale_parsed(&num, factor)?;
    let formatted = format_amount(&scaled);
    if suffix.is_empty() {
        Ok(formatted)
    } else {
        Ok(format!("{formatted}{suffix}"))
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum AmountStyle {
    Integer,
    Decimal { places: usize },
    Fraction,
    Mixed,
}

#[derive(Debug, Clone, PartialEq)]
struct ParsedAmount {
    /// Value as a reduced rational (numerator / denominator).
    num: i64,
    den: i64,
    style: AmountStyle,
}

fn split_leading_amount(s: &str) -> Result<(ParsedAmount, &str), AmountError> {
    let trimmed = s.trim_start();
    if trimmed.is_empty() {
        return Err(AmountError::Unparseable);
    }

    // Mixed number: `1 1/2` or `1-1/2`
    if let Some((whole, rest)) = split_mixed(trimmed) {
        let (frac_num, frac_den, after) = parse_fraction_prefix(rest)?;
        let value_num = whole
            .checked_mul(frac_den)
            .and_then(|v| v.checked_add(frac_num))
            .ok_or(AmountError::Overflow)?;
        let amount = ParsedAmount {
            num: value_num,
            den: frac_den,
            style: AmountStyle::Mixed,
        };
        return Ok((reduce(amount)?, after));
    }

    // Proper fraction: `1/2`
    if let Ok((n, d, after)) = parse_fraction_prefix(trimmed) {
        let amount = ParsedAmount {
            num: n,
            den: d,
            style: AmountStyle::Fraction,
        };
        return Ok((reduce(amount)?, after));
    }

    // Decimal or integer
    let (number_end, places) = scan_decimal(trimmed)?;
    let number = &trimmed[..number_end];
    let after = &trimmed[number_end..];
    let value: f64 = number.parse().map_err(|_| AmountError::Unparseable)?;
    if !value.is_finite() {
        return Err(AmountError::Overflow);
    }
    let style = if places > 0 {
        AmountStyle::Decimal { places }
    } else {
        AmountStyle::Integer
    };
    let amount = float_to_rational(value, style)?;
    Ok((amount, after))
}

fn split_mixed(s: &str) -> Option<(i64, &str)> {
    let bytes = s.as_bytes();
    let mut i = 0;
    if i < bytes.len() && (bytes[i] == b'+' || bytes[i] == b'-') {
        // Leading sign only for the whole part when followed by digits + separator.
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

fn parse_fraction_prefix(s: &str) -> Result<(i64, i64, &str), AmountError> {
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
        return Err(AmountError::Unparseable);
    }
    if i >= bytes.len() || bytes[i] != b'/' {
        return Err(AmountError::Unparseable);
    }
    let num: i64 = s[..i].parse().map_err(|_| AmountError::Unparseable)?;
    i += 1;
    let den_start = i;
    while i < bytes.len() && bytes[i].is_ascii_digit() {
        i += 1;
    }
    if i == den_start {
        return Err(AmountError::Unparseable);
    }
    let den: i64 = s[den_start..i]
        .parse()
        .map_err(|_| AmountError::Unparseable)?;
    if den == 0 {
        return Err(AmountError::Unparseable);
    }
    Ok((num, den, &s[i..]))
}

fn scan_decimal(s: &str) -> Result<(usize, usize), AmountError> {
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
        return Err(AmountError::Unparseable);
    }
    let mut places = 0usize;
    if i < bytes.len() && bytes[i] == b'.' {
        i += 1;
        let frac_start = i;
        while i < bytes.len() && bytes[i].is_ascii_digit() {
            i += 1;
        }
        if i == frac_start {
            return Err(AmountError::Unparseable);
        }
        places = i - frac_start;
    }
    Ok((i, places))
}

fn finite_or_overflow(value: f64) -> Result<f64, AmountError> {
    if value.is_finite() {
        Ok(value)
    } else {
        Err(AmountError::Overflow)
    }
}

fn f64_to_i64_checked(value: f64) -> Result<i64, AmountError> {
    let value = finite_or_overflow(value)?;
    if value > i64::MAX as f64 || value < i64::MIN as f64 {
        return Err(AmountError::Overflow);
    }
    Ok(value.round() as i64)
}

fn float_to_rational(value: f64, style: AmountStyle) -> Result<ParsedAmount, AmountError> {
    let value = finite_or_overflow(value)?;
    match style {
        AmountStyle::Integer => Ok(ParsedAmount {
            num: f64_to_i64_checked(value)?,
            den: 1,
            style,
        }),
        AmountStyle::Decimal { places } => {
            let scale = 10i64
                .checked_pow(places as u32)
                .ok_or(AmountError::Overflow)?;
            let num = f64_to_i64_checked(value * scale as f64)?;
            reduce(ParsedAmount {
                num,
                den: scale,
                style,
            })
        }
        AmountStyle::Fraction | AmountStyle::Mixed => {
            // Fallback; callers normally build these from integer parts.
            approx_rational(value, style)
        }
    }
}

fn approx_rational(value: f64, style: AmountStyle) -> Result<ParsedAmount, AmountError> {
    let value = finite_or_overflow(value)?;
    // Farey / continued-fraction approximation with small denominators.
    let mut best = ParsedAmount {
        num: f64_to_i64_checked(value)?,
        den: 1,
        style,
    };
    let mut best_err = (value - best.num as f64).abs();
    for den in 2..=64 {
        let num = f64_to_i64_checked(value * den as f64)?;
        let err = (value - (num as f64 / den as f64)).abs();
        if err < best_err - 1e-12 {
            best_err = err;
            best = ParsedAmount { num, den, style };
        }
    }
    reduce(best)
}

fn reduce(mut a: ParsedAmount) -> Result<ParsedAmount, AmountError> {
    if a.den == 0 {
        return Err(AmountError::Unparseable);
    }
    if a.den < 0 {
        a.num = a.num.checked_neg().ok_or(AmountError::Overflow)?;
        a.den = a.den.checked_neg().ok_or(AmountError::Overflow)?;
    }
    let g = gcd(a.num.saturating_abs(), a.den.saturating_abs());
    if g > 1 {
        a.num /= g;
        a.den /= g;
    }
    Ok(a)
}

fn gcd(mut a: i64, mut b: i64) -> i64 {
    while b != 0 {
        let t = b;
        b = a % b;
        a = t;
    }
    a
}

fn scale_pow10_f64(places: i32) -> Result<f64, AmountError> {
    if !(0..=15).contains(&places) {
        return Err(AmountError::Overflow);
    }
    finite_or_overflow(10f64.powi(places))
}

fn scale_parsed(amount: &ParsedAmount, factor: f64) -> Result<ParsedAmount, AmountError> {
    let factor = finite_or_overflow(factor)?;
    if factor <= 0.0 {
        return Err(AmountError::Unparseable);
    }
    let value = amount.num as f64 / amount.den as f64;
    let scaled = finite_or_overflow(value * factor)?;
    match amount.style {
        AmountStyle::Fraction | AmountStyle::Mixed => {
            // Prefer exact rational when factor is a simple dyadic / unit fraction.
            if let Some(f) = simple_factor_rational(factor) {
                let num = amount
                    .num
                    .checked_mul(f.0)
                    .ok_or(AmountError::Overflow)?;
                let den = amount
                    .den
                    .checked_mul(f.1)
                    .ok_or(AmountError::Overflow)?;
                return reduce(ParsedAmount {
                    num,
                    den,
                    style: amount.style,
                });
            }
            approx_rational(scaled, amount.style)
        }
        AmountStyle::Integer => {
            if (scaled - scaled.round()).abs() < 1e-9 {
                Ok(ParsedAmount {
                    num: f64_to_i64_checked(scaled)?,
                    den: 1,
                    style: AmountStyle::Integer,
                })
            } else {
                // Half / third results stay as friendly fractions.
                approx_rational(scaled, AmountStyle::Fraction)
            }
        }
        AmountStyle::Decimal { places } => {
            // Keep at least the original places; allow one extra when needed.
            let mut out_places = places;
            let scale = scale_pow10_f64(out_places as i32)?;
            let mut candidate = finite_or_overflow((scaled * scale).round() / scale)?;
            if (candidate - scaled).abs() > 10f64.powi(-(out_places as i32) - 1) {
                out_places = places.checked_add(1).ok_or(AmountError::Overflow)?;
                let scale = scale_pow10_f64(out_places as i32)?;
                candidate = finite_or_overflow((scaled * scale).round() / scale)?;
            }
            let den = 10i64
                .checked_pow(out_places as u32)
                .ok_or(AmountError::Overflow)?;
            let num = f64_to_i64_checked(candidate * den as f64)?;
            reduce(ParsedAmount {
                num,
                den,
                style: AmountStyle::Decimal {
                    places: out_places,
                },
            })
        }
    }
}

fn simple_factor_rational(factor: f64) -> Option<(i64, i64)> {
    const CANDIDATES: &[(i64, i64)] = &[
        (1, 1),
        (2, 1),
        (3, 1),
        (4, 1),
        (1, 2),
        (1, 3),
        (1, 4),
        (3, 2),
        (2, 3),
        (3, 4),
        (4, 3),
    ];
    for &(n, d) in CANDIDATES {
        let v = n as f64 / d as f64;
        if (v - factor).abs() < 1e-9 {
            return Some((n, d));
        }
    }
    None
}

fn format_amount(amount: &ParsedAmount) -> String {
    let reduced = match reduce(amount.clone()) {
        Ok(a) => a,
        Err(_) => {
            return amount.num.to_string();
        }
    };
    if reduced.den == 1 {
        return reduced.num.to_string();
    }

    match amount.style {
        AmountStyle::Decimal { places } => {
            let value = reduced.num as f64 / reduced.den as f64;
            format_decimal(value, places)
        }
        AmountStyle::Integer => {
            // Integer input scaled to a non-integer: prefer a compact fraction.
            format_fraction(reduced.num, reduced.den)
        }
        AmountStyle::Fraction => format_fraction(reduced.num, reduced.den),
        AmountStyle::Mixed => format_mixed(reduced.num, reduced.den),
    }
}

fn format_decimal(value: f64, places: usize) -> String {
    let mut s = format!("{value:.places$}", places = places);
    if s.contains('.') {
        while s.ends_with('0') {
            s.pop();
        }
        if s.ends_with('.') {
            s.pop();
        }
    }
    s
}

fn format_fraction(num: i64, den: i64) -> String {
    if den == 1 {
        return num.to_string();
    }
    if num.abs() > den {
        return format_mixed(num, den);
    }
    format!("{num}/{den}")
}

fn format_mixed(num: i64, den: i64) -> String {
    if den == 1 {
        return num.to_string();
    }
    let sign = if num < 0 { "-" } else { "" };
    let num = num.abs();
    let whole = num / den;
    let rem = num % den;
    if whole == 0 {
        format!("{sign}{rem}/{den}")
    } else if rem == 0 {
        format!("{sign}{whole}")
    } else {
        format!("{sign}{whole} {rem}/{den}")
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn scales_integer_yield_and_quantities_2x() {
        let src = "---\n$pkm:\n  title: Chili\n# comment\n$recipe:\n  yield: 4 servings\n  ingredients:\n    - quantity: \"2\"\n      unit: cup\n      name: tomatoes\n    - quantity: \"1\"\n      unit: tsp\n      name: salt\n---\nBody  \n";
        let out = scale_recipe_yield(src, 2.0).unwrap();
        assert!(out.contains("yield: 8 servings"));
        assert!(out.contains("quantity: \"4\""));
        assert!(out.contains("quantity: \"2\""));
        assert!(out.contains("# comment"));
        assert!(out.ends_with("Body  \n"));
        assert!(out.contains("unit: cup"));
    }

    #[test]
    fn scales_fractions_half() {
        let src = "---\n$recipe:\n  yield: 4\n  ingredients:\n    - quantity: \"1/2\"\n      unit: cup\n      name: butter\n    - quantity: \"1 1/2\"\n      unit: cup\n      name: flour\n---\n";
        let out = scale_recipe_yield(src, 0.5).unwrap();
        assert!(out.contains("yield: 2"));
        assert!(out.contains("quantity: \"1/4\""));
        assert!(out.contains("quantity: \"3/4\""));
    }

    #[test]
    fn rejects_non_positive_factor() {
        let src = "---\n$recipe:\n  yield: 1\n---\n";
        assert_eq!(
            scale_recipe_yield(src, 0.0).unwrap_err(),
            ScaleError::InvalidFactor
        );
        assert_eq!(
            scale_recipe_yield(src, -1.0).unwrap_err(),
            ScaleError::InvalidFactor
        );
        assert_eq!(
            scale_recipe_yield(src, 1e15).unwrap_err(),
            ScaleError::InvalidFactor
        );
    }
}
