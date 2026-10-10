//! Durable atomic file replace: temp + flush + rename.
//!
//! Bytes are written to `<path>.tmp.<pid>`, flushed with `sync_all` (`fsync` on
//! Unix, `FlushFileBuffers` on Windows), then renamed over the target. The temp
//! file is removed if write, flush, or replace fails.

use std::fs::{self, File};
#[cfg(not(windows))]
use std::io;
use std::io::Write;
use std::path::{Path, PathBuf};

use super::FsError;

/// Write `content` so readers never see a partial target file.
///
/// Parent directories are created as needed. The caller-owned slice is streamed
/// to disk; it is not copied into a second buffer.
pub fn write_atomic(target_path: &Path, content: &[u8]) -> Result<(), FsError> {
    if let Some(parent) = target_path.parent() {
        if !parent.as_os_str().is_empty() {
            fs::create_dir_all(parent)?;
        }
    }

    let tmp_path = tmp_path_for(target_path);
    let mut guard = TmpGuard {
        path: tmp_path.clone(),
        persist: false,
    };

    {
        let mut file = File::create(&tmp_path)?;
        file.write_all(content)?;
        // sync_all → fsync (Unix) / FlushFileBuffers (Windows).
        file.sync_all()?;
    }

    atomic_replace(&tmp_path, target_path)?;
    guard.persist = true;

    #[cfg(unix)]
    sync_parent_dir(target_path);

    Ok(())
}

pub(crate) fn tmp_path_for(target_path: &Path) -> PathBuf {
    let mut raw = target_path.as_os_str().to_os_string();
    raw.push(format!(".tmp.{}", std::process::id()));
    PathBuf::from(raw)
}

struct TmpGuard {
    path: PathBuf,
    persist: bool,
}

impl Drop for TmpGuard {
    fn drop(&mut self) {
        if !self.persist {
            let _ = fs::remove_file(&self.path);
        }
    }
}

#[cfg(windows)]
mod win {
    use std::io;
    use std::os::windows::ffi::OsStrExt;
    use std::path::Path;

    const MOVEFILE_REPLACE_EXISTING: u32 = 0x0000_0001;
    const MOVEFILE_WRITE_THROUGH: u32 = 0x0000_0008;

    #[link(name = "kernel32")]
    extern "system" {
        fn MoveFileExW(
            lp_existing_file_name: *const u16,
            lp_new_file_name: *const u16,
            dw_flags: u32,
        ) -> i32;
    }

    pub(super) fn atomic_replace(from: &Path, to: &Path) -> io::Result<()> {
        fn wide(path: &Path) -> Vec<u16> {
            path.as_os_str()
                .encode_wide()
                .chain(std::iter::once(0))
                .collect()
        }

        let from_w = wide(from);
        let to_w = wide(to);
        let ok = unsafe {
            MoveFileExW(
                from_w.as_ptr(),
                to_w.as_ptr(),
                MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH,
            )
        };
        if ok == 0 {
            Err(io::Error::last_os_error())
        } else {
            Ok(())
        }
    }
}

#[cfg(windows)]
use win::atomic_replace;

#[cfg(not(windows))]
fn atomic_replace(from: &Path, to: &Path) -> io::Result<()> {
    fs::rename(from, to)
}

#[cfg(unix)]
fn sync_parent_dir(path: &Path) {
    let parent = match path.parent() {
        Some(p) if !p.as_os_str().is_empty() => p,
        _ => Path::new("."),
    };
    if let Ok(dir) = File::open(parent) {
        let _ = dir.sync_all();
    }
}

pub(crate) fn is_atomic_tmp_name(name: &str) -> bool {
    match name.rsplit_once(".tmp.") {
        Some((_, pid)) if !pid.is_empty() && pid.chars().all(|c| c.is_ascii_digit()) => true,
        _ => false,
    }
}
