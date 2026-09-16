//! Crash / DoS stress coverage for CST parse, patch nesting, and scale math.

use marlinspike_core::{
    parse, scale_recipe_yield, ScaleError, MAX_NESTING_DEPTH,
};

fn recipe_stub() -> &'static str {
    "---\n$recipe:\n  yield: 4 servings\n  ingredients:\n    - quantity: \"2\"\n      unit: cup\n      name: flour\n---\nBody  \n"
}

#[test]
fn null_bytes_do_not_panic_and_round_trip() {
    let src = "---\n$pkm:\n  title: a\0b\n---\nHello\0world  \n";
    let parsed = parse(src);
    assert_eq!(parsed.to_source(), src);
}

#[test]
fn unclosed_frontmatter_fence_reports_error_without_panic() {
    let src = "---\n$recipe:\n  yield: 1\n# never closed\nBody text\n";
    let parsed = parse(src);
    assert_eq!(parsed.to_source(), src);
    assert!(
        parsed
            .errors
            .iter()
            .any(|e| e.contains("unclosed frontmatter fence")),
        "expected unclosed fence error, got {:?}",
        parsed.errors
    );
}

#[test]
fn deeply_nested_yaml_lists_exceeding_ceiling_report_error() {
    // Nested mapping depth 100+ (above MAX_NESTING_DEPTH).
    let mut src = String::from("---\n");
    let depth = MAX_NESTING_DEPTH + 40;
    for i in 0..depth {
        src.push_str(&format!("{:width$}item{i}:\n", "", width = i * 2));
    }
    src.push_str(&format!(
        "{:width$}- nested\n---\n",
        "",
        width = depth * 2
    ));

    let parsed = parse(&src);
    assert_eq!(parsed.to_source(), src);
    assert!(
        parsed
            .errors
            .iter()
            .any(|e| e.contains("maximum depth")),
        "expected nesting depth error for depth {depth}, got {:?}",
        parsed.errors
    );
}

#[test]
fn deeply_nested_blockquote_marks_report_error() {
    let marks = "> ".repeat(MAX_NESTING_DEPTH + 8);
    let src = format!("{marks}quoted\n");
    let parsed = parse(&src);
    assert_eq!(parsed.to_source(), src);
    assert!(
        parsed
            .errors
            .iter()
            .any(|e| e.contains("blockquote") && e.contains("maximum depth")),
        "expected blockquote depth error, got {:?}",
        parsed.errors
    );
}

#[test]
fn extreme_scale_factor_is_rejected_gracefully() {
    let src = recipe_stub();
    let err = scale_recipe_yield(src, 1e15).expect_err("1e15 must be rejected");
    assert_eq!(err, ScaleError::InvalidFactor);

    let err = scale_recipe_yield(src, 0.0).expect_err("zero must be rejected");
    assert_eq!(err, ScaleError::InvalidFactor);

    let err = scale_recipe_yield(src, f64::NAN).expect_err("NaN must be rejected");
    assert_eq!(err, ScaleError::InvalidFactor);

    let err = scale_recipe_yield(src, f64::INFINITY).expect_err("Inf must be rejected");
    assert_eq!(err, ScaleError::InvalidFactor);

    // Sane factor still works.
    let out = scale_recipe_yield(src, 2.0).expect("2x scale");
    assert!(out.contains("yield: 8 servings"));
    assert!(out.contains("quantity: \"4\""));
}
