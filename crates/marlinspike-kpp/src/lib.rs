//! Stdio JSON-RPC 2.0 adapter for Marlinspike.
//!
//! Framing is one JSON object per line on `stdin`/`stdout`. This crate opens
//! no sockets, HTTP listeners, or background ports.

pub mod error;
pub mod protocol;
pub mod server;

pub use error::{KppError, Result};
pub use protocol::{JsonRpcError, JsonRpcRequest, JsonRpcResponse, ADAPTER_VERSION};
pub use server::{handle_frame, run_stdio_loop};
