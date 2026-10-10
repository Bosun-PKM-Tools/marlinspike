use std::fs;
use std::io::{BufRead, Write};
use std::path::PathBuf;

use marlinspike_ast::{apply_frontmatter_patch, parse, syntax_to_json};
use marlinspike_core::{toggle_task_state, write_atomic, TaskState};
use marlinspike_syntax::{
    convert_recipe_units, insert_recipe_step, reorder_recipe_steps, scale_nutrition,
    scale_recipe_yield, UnitSystem,
};
use serde_json::{json, Value};

use crate::error::Result;
use crate::protocol::{
    JsonRpcError, JsonRpcRequest, JsonRpcResponse, ADAPTER_VERSION, JSONRPC_VERSION,
};

/// Read newline-delimited JSON-RPC 2.0 frames and write one response per line.
pub fn run_stdio_loop<R: BufRead, W: Write>(reader: R, mut writer: W) -> Result<()> {
    for line in reader.lines() {
        let line = line?;
        if line.trim().is_empty() {
            continue;
        }
        if let Some(resp) = handle_frame(&line) {
            serde_json::to_writer(&mut writer, &resp)?;
            writer.write_all(b"\n")?;
            writer.flush()?;
        }
    }
    Ok(())
}

/// Handle a single JSON-RPC 2.0 frame. Notifications (no `id`) return `None`.
pub fn handle_frame(line: &str) -> Option<JsonRpcResponse> {
    let value: Value = match serde_json::from_str(line) {
        Ok(v) => v,
        Err(err) => {
            return Some(JsonRpcResponse::error(
                None,
                JsonRpcError::parse(format!("Parse error: {err}")),
            ));
        }
    };

    if value.is_array() {
        return Some(JsonRpcResponse::error(
            None,
            JsonRpcError::invalid_request("batch requests are not supported"),
        ));
    }

    let req: JsonRpcRequest = match serde_json::from_value(value) {
        Ok(r) => r,
        Err(err) => {
            return Some(JsonRpcResponse::error(
                None,
                JsonRpcError::invalid_request(format!("Invalid Request: {err}")),
            ));
        }
    };

    if req.jsonrpc != JSONRPC_VERSION {
        return Some(JsonRpcResponse::error(
            req.id.clone(),
            JsonRpcError::invalid_request("jsonrpc must be \"2.0\""),
        ));
    }

    // Notifications: no response.
    if req.id.is_none() {
        let _ = dispatch(&req.method, req.params.as_ref());
        return None;
    }

    match dispatch(&req.method, req.params.as_ref()) {
        Ok(result) => Some(JsonRpcResponse::ok(req.id, result)),
        Err(error) => Some(JsonRpcResponse::error(req.id, error)),
    }
}

fn dispatch(method: &str, params: Option<&Value>) -> std::result::Result<Value, JsonRpcError> {
    match method {
        "marlinspike.ping" => ping(),
        "marlinspike.parse_ast" => parse_ast(params),
        "marlinspike.patch_frontmatter" => patch_frontmatter(params),
        "marlinspike.scale_recipe" => scale_recipe(params),
        "marlinspike.scale_nutrition" => scale_nutrition_rpc(params),
        "marlinspike.convert_units" => convert_units(params),
        "marlinspike.reorder_steps" => reorder_steps(params),
        "marlinspike.insert_step" => insert_step(params),
        "marlinspike.parse_cst" => parse_cst(params),
        "marlinspike.toggle_task" => toggle_task(params),
        other => Err(JsonRpcError::method_not_found(other)),
    }
}

fn ping() -> std::result::Result<Value, JsonRpcError> {
    Ok(json!({
        "pong": true,
        "adapter": "marlinspike-kpp",
        "version": ADAPTER_VERSION,
    }))
}

fn parse_ast(params: Option<&Value>) -> std::result::Result<Value, JsonRpcError> {
    let path = require_path(params, "path")?;
    let source = fs::read_to_string(&path)
        .map_err(|err| JsonRpcError::application(err.to_string(), None))?;
    let parsed = parse(&source);
    let mut tree = syntax_to_json(&parsed.syntax());
    if let Some(obj) = tree.as_object_mut() {
        obj.insert("path".into(), json!(path.display().to_string()));
        obj.insert("errors".into(), json!(parsed.errors));
    }
    Ok(tree)
}

fn parse_cst(params: Option<&Value>) -> std::result::Result<Value, JsonRpcError> {
    // Alias kept for Harbormaster `parse_cst` callers; same payload as parse_ast.
    parse_ast(params)
}

fn patch_frontmatter(params: Option<&Value>) -> std::result::Result<Value, JsonRpcError> {
    let path = require_path(params, "path")?;
    let patch = params
        .and_then(|p| p.get("patch"))
        .ok_or_else(|| JsonRpcError::invalid_params("missing params.patch"))?;
    if !patch.is_object() {
        return Err(JsonRpcError::invalid_params(
            "params.patch must be an object",
        ));
    }

    let source = fs::read_to_string(&path)
        .map_err(|err| JsonRpcError::application(err.to_string(), None))?;
    let patched = apply_frontmatter_patch(&source, patch).map_err(|err| {
        JsonRpcError::application(
            err.to_string(),
            Some(json!({ "path": path.display().to_string() })),
        )
    })?;
    fs::write(&path, &patched).map_err(|err| JsonRpcError::application(err.to_string(), None))?;

    Ok(json!({
        "ok": true,
        "patched": true,
        "path": path.display().to_string(),
    }))
}

fn scale_recipe(params: Option<&Value>) -> std::result::Result<Value, JsonRpcError> {
    let path = require_path(params, "path")?;
    let factor = params
        .and_then(|p| p.get("factor"))
        .and_then(|v| v.as_f64())
        .ok_or_else(|| JsonRpcError::invalid_params("params.factor must be a number"))?;

    let source = fs::read_to_string(&path)
        .map_err(|err| JsonRpcError::application(err.to_string(), None))?;
    let scaled = scale_recipe_yield(&source, factor).map_err(|err| {
        JsonRpcError::application(
            err.to_string(),
            Some(json!({ "path": path.display().to_string() })),
        )
    })?;
    fs::write(&path, &scaled).map_err(|err| JsonRpcError::application(err.to_string(), None))?;

    Ok(json!({
        "ok": true,
        "scaled": true,
        "factor": factor,
        "path": path.display().to_string(),
    }))
}

fn scale_nutrition_rpc(params: Option<&Value>) -> std::result::Result<Value, JsonRpcError> {
    let path = require_path(params, "path")?;
    let factor = params
        .and_then(|p| p.get("factor"))
        .and_then(|v| v.as_f64())
        .ok_or_else(|| JsonRpcError::invalid_params("params.factor must be a number"))?;

    let source = fs::read_to_string(&path)
        .map_err(|err| JsonRpcError::application(err.to_string(), None))?;
    let scaled = scale_nutrition(&source, factor).map_err(|err| {
        JsonRpcError::application(
            err.to_string(),
            Some(json!({ "path": path.display().to_string() })),
        )
    })?;
    fs::write(&path, &scaled).map_err(|err| JsonRpcError::application(err.to_string(), None))?;

    Ok(json!({
        "ok": true,
        "scaled": true,
        "factor": factor,
        "path": path.display().to_string(),
    }))
}

fn convert_units(params: Option<&Value>) -> std::result::Result<Value, JsonRpcError> {
    let path = require_path(params, "path")?;
    let target_raw = params
        .and_then(|p| p.get("target_system"))
        .and_then(|v| v.as_str())
        .ok_or_else(|| {
            JsonRpcError::invalid_params("params.target_system must be \"metric\" or \"imperial\"")
        })?;
    let target_system = UnitSystem::parse(target_raw).ok_or_else(|| {
        JsonRpcError::invalid_params("params.target_system must be \"metric\" or \"imperial\"")
    })?;

    let source = fs::read_to_string(&path)
        .map_err(|err| JsonRpcError::application(err.to_string(), None))?;
    let converted = convert_recipe_units(&source, target_system).map_err(|err| {
        JsonRpcError::application(
            err.to_string(),
            Some(json!({ "path": path.display().to_string() })),
        )
    })?;
    fs::write(&path, &converted).map_err(|err| JsonRpcError::application(err.to_string(), None))?;

    Ok(json!({
        "ok": true,
        "converted": true,
        "target_system": target_raw,
        "path": path.display().to_string(),
    }))
}

fn reorder_steps(params: Option<&Value>) -> std::result::Result<Value, JsonRpcError> {
    let path = require_path(params, "path")?;
    let order = require_usize_array(params, "order")?;

    let source = fs::read_to_string(&path)
        .map_err(|err| JsonRpcError::application(err.to_string(), None))?;
    let reordered = reorder_recipe_steps(&source, &order).map_err(|err| {
        JsonRpcError::application(
            err.to_string(),
            Some(json!({ "path": path.display().to_string() })),
        )
    })?;
    fs::write(&path, &reordered).map_err(|err| JsonRpcError::application(err.to_string(), None))?;

    Ok(json!({
        "ok": true,
        "reordered": true,
        "order": order,
        "path": path.display().to_string(),
    }))
}

fn insert_step(params: Option<&Value>) -> std::result::Result<Value, JsonRpcError> {
    let path = require_path(params, "path")?;
    let index = params
        .and_then(|p| p.get("index"))
        .and_then(|v| v.as_u64())
        .ok_or_else(|| {
            JsonRpcError::invalid_params("params.index must be a non-negative integer")
        })? as usize;
    let content = params
        .and_then(|p| p.get("content"))
        .and_then(|v| v.as_str())
        .ok_or_else(|| JsonRpcError::invalid_params("params.content must be a string"))?;

    let source = fs::read_to_string(&path)
        .map_err(|err| JsonRpcError::application(err.to_string(), None))?;
    let inserted = insert_recipe_step(&source, index, content).map_err(|err| {
        JsonRpcError::application(
            err.to_string(),
            Some(json!({ "path": path.display().to_string() })),
        )
    })?;
    fs::write(&path, &inserted).map_err(|err| JsonRpcError::application(err.to_string(), None))?;

    Ok(json!({
        "ok": true,
        "inserted": true,
        "index": index,
        "path": path.display().to_string(),
    }))
}

fn toggle_task(params: Option<&Value>) -> std::result::Result<Value, JsonRpcError> {
    let path = require_path(params, "path")?;
    // `offset` is a byte offset into the UTF-8 note buffer (matches
    // `toggle_task_state`); it must land inside the 3-byte checkbox token.
    let offset = params
        .and_then(|p| p.get("offset"))
        .and_then(|v| v.as_u64())
        .ok_or_else(|| {
            JsonRpcError::invalid_params("params.offset must be a non-negative integer")
        })? as usize;
    let state_raw = params
        .and_then(|p| p.get("state"))
        .and_then(|v| v.as_str())
        .ok_or_else(|| JsonRpcError::invalid_params("params.state must be a string"))?;
    let (target, canonical) = parse_task_state(state_raw)?;

    let source = fs::read_to_string(&path)
        .map_err(|err| JsonRpcError::application(err.to_string(), None))?;
    let updated = toggle_task_state(&source, offset, target).map_err(|err| {
        JsonRpcError::application(
            err.to_string(),
            Some(json!({ "path": path.display().to_string(), "offset": offset })),
        )
    })?;
    write_atomic(&path, updated.as_bytes()).map_err(|err| {
        JsonRpcError::application(
            err.to_string(),
            Some(json!({ "path": path.display().to_string() })),
        )
    })?;

    Ok(json!({
        "ok": true,
        "path": path.display().to_string(),
        "state": canonical,
    }))
}

/// Map wire state names (and aliases) onto [`TaskState`], returning the
/// canonical wire string applied by the mutation.
fn parse_task_state(raw: &str) -> std::result::Result<(TaskState, &'static str), JsonRpcError> {
    match raw {
        "todo" | "pending" => Ok((TaskState::Unchecked, "todo")),
        "doing" | "active" => Ok((TaskState::InProgress, "doing")),
        "done" | "completed" => Ok((TaskState::Completed, "done")),
        "cancelled" | "canceled" => Ok((TaskState::Cancelled, "cancelled")),
        "blocked" => Ok((TaskState::Blocked, "blocked")),
        other => Err(JsonRpcError::invalid_params(format!(
            "params.state must be one of todo|doing|done|cancelled|blocked \
             (aliases: pending|active|completed); got {other:?}"
        ))),
    }
}

fn require_usize_array(
    params: Option<&Value>,
    key: &str,
) -> std::result::Result<Vec<usize>, JsonRpcError> {
    let arr = params
        .and_then(|p| p.get(key))
        .and_then(|v| v.as_array())
        .ok_or_else(|| {
            JsonRpcError::invalid_params(format!("params.{key} must be an array of integers"))
        })?;
    arr.iter()
        .map(|v| {
            v.as_u64().map(|n| n as usize).ok_or_else(|| {
                JsonRpcError::invalid_params(format!("params.{key} must be an array of integers"))
            })
        })
        .collect()
}

fn require_path(params: Option<&Value>, key: &str) -> std::result::Result<PathBuf, JsonRpcError> {
    let obj = params
        .ok_or_else(|| JsonRpcError::invalid_params("params must be an object"))?
        .as_object()
        .ok_or_else(|| JsonRpcError::invalid_params("params must be an object"))?;
    let raw = obj
        .get(key)
        .ok_or_else(|| JsonRpcError::invalid_params(format!("missing params.{key}")))?;
    let s = raw
        .as_str()
        .ok_or_else(|| JsonRpcError::invalid_params(format!("params.{key} must be a string")))?;
    Ok(PathBuf::from(s))
}
