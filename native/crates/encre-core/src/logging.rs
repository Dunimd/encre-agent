//! Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
//!
//! This file is part of Encre Agent.
//! The Encre Agent project belongs to the Dunimd Team.
//!
//! Licensed under the Apache License, Version 2.0 (the "License");
//! You may not use this file except in compliance with the License.
//! You may obtain a copy of the License at
//!
//!     http://www.apache.org/licenses/LICENSE-2.0
//!
//! Unless required by applicable law or agreed to in writing, software
//! distributed under the License is distributed on an "AS IS" BASIS,
//! WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
//! See the License for the specific language governing permissions and
//! limitations under the License.
//!
//! DISCLAIMER: Users must comply with applicable AI regulations.
//! Non-compliance may result in service termination or legal liability.

//! Unified native logging facade.
//!
//! Rust records share the Python pipeline's canonical fields (level, logger
//! name, module:line, message) and are bridged through a pluggable sink. The
//! Python host installs a sink in [`crate::logging::set_log_sink`] that forwards
//! records to the canonical loguru pipeline; without a sink, records are
//! written to stderr in the canonical text format.

use std::fmt;
use std::sync::{Arc, Mutex, OnceLock};
use std::time::{SystemTime, UNIX_EPOCH};

/// Canonical log severity.
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub enum Level {
    Debug = 10,
    Info = 20,
    Warn = 30,
    Error = 40,
}

impl Level {
    pub fn as_str(self) -> &'static str {
        match self {
            Level::Debug => "DEBUG",
            Level::Info => "INFO",
            Level::Warn => "WARNING",
            Level::Error => "ERROR",
        }
    }

    pub fn parse(value: &str) -> Self {
        match value.trim().to_ascii_uppercase().as_str() {
            "TRACE" | "DEBUG" => Level::Debug,
            "WARN" | "WARNING" => Level::Warn,
            "ERROR" | "CRITICAL" => Level::Error,
            _ => Level::Info,
        }
    }
}

/// One canonical log record emitted by the native core.
#[derive(Debug, Clone)]
pub struct LogRecord {
    pub level: Level,
    pub target: String,
    pub module: String,
    pub line: u32,
    pub message: String,
}

impl fmt::Display for LogRecord {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(
            f,
            "{} | {:<8} | {} | {}:{} | {}",
            timestamp_utc(),
            self.level.as_str(),
            self.target,
            self.module,
            self.line,
            self.message
        )
    }
}

/// Sink callback type shared with the host.
pub type LogSink = Arc<dyn Fn(&LogRecord) + Send + Sync>;

static SINK: OnceLock<Mutex<Option<LogSink>>> = OnceLock::new();
static MAX_LEVEL: OnceLock<Mutex<Level>> = OnceLock::new();

fn sink_slot() -> &'static Mutex<Option<LogSink>> {
    SINK.get_or_init(|| Mutex::new(None))
}

fn level_slot() -> &'static Mutex<Level> {
    MAX_LEVEL.get_or_init(|| {
        let configured = std::env::var("ENCRE_LOG_LEVEL")
            .map(|value| Level::parse(&value))
            .unwrap_or(Level::Info);
        Mutex::new(configured)
    })
}

/// Install (or clear) the host sink. Returns whether the level passes the
/// current filter.
pub fn set_log_sink(sink: Option<LogSink>) {
    if let Ok(mut slot) = sink_slot().lock() {
        *slot = sink;
    }
}

/// Override the minimum level at runtime.
pub fn set_log_level(level: Level) {
    if let Ok(mut slot) = level_slot().lock() {
        *slot = level;
    }
}

/// Whether records at *level* pass the active filter.
pub fn enabled(level: Level) -> bool {
    level_slot()
        .lock()
        .map(|slot| level >= *slot)
        .unwrap_or(true)
}

/// Canonical logger component for a Rust module path.
pub fn logger_target(module_path: &str) -> String {
    let suffix = module_path.strip_prefix("encre::").unwrap_or(module_path);
    format!("encre.native.{}", suffix.replace("::", "."))
}

/// Emit one canonical record.
pub fn log(level: Level, module_path: &str, module: &str, line: u32, message: impl Into<String>) {
    if !enabled(level) {
        return;
    }
    let record = LogRecord {
        level,
        target: logger_target(module_path),
        module: module.to_string(),
        line,
        message: message.into(),
    };
    let forwarded = sink_slot()
        .lock()
        .ok()
        .and_then(|slot| slot.clone())
        .map(|sink| {
            sink(&record);
            true
        })
        .unwrap_or(false);
    if !forwarded {
        eprintln!("{record}");
    }
}

fn timestamp_utc() -> String {
    let now = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default();
    let total_secs = now.as_secs() as i64;
    let millis = now.subsec_millis();
    let days = total_secs.div_euclid(86_400);
    let secs_of_day = total_secs.rem_euclid(86_400);
    let (year, month, day) = civil_from_days(days);
    let hour = secs_of_day / 3600;
    let minute = (secs_of_day % 3600) / 60;
    let second = secs_of_day % 60;
    format!(
        "{year:04}-{month:02}-{day:02}T{hour:02}:{minute:02}:{second:02}.{millis:03}Z"
    )
}

/// Howard Hinnant's civil-from-days algorithm (days since 1970-01-01).
fn civil_from_days(days: i64) -> (i64, i64, i64) {
    let z = days + 719_468;
    let era = if z >= 0 { z } else { z - 146_096 } / 146_097;
    let doe = z - era * 146_097;
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let y = yoe + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = mp + if mp < 10 { 3 } else { -9 };
    (y + i64::from(m <= 2), m, d)
}

#[macro_export]
macro_rules! log_debug {
    ($($arg:tt)*) => {{
        if $crate::logging::enabled($crate::logging::Level::Debug) {
            $crate::logging::log(
                $crate::logging::Level::Debug,
                module_path!(),
                file!(),
                line!(),
                format!($($arg)*),
            );
        }
    }};
}

#[macro_export]
macro_rules! log_info {
    ($($arg:tt)*) => {{
        if $crate::logging::enabled($crate::logging::Level::Info) {
            $crate::logging::log(
                $crate::logging::Level::Info,
                module_path!(),
                file!(),
                line!(),
                format!($($arg)*),
            );
        }
    }};
}

#[macro_export]
macro_rules! log_warn {
    ($($arg:tt)*) => {{
        if $crate::logging::enabled($crate::logging::Level::Warn) {
            $crate::logging::log(
                $crate::logging::Level::Warn,
                module_path!(),
                file!(),
                line!(),
                format!($($arg)*),
            );
        }
    }};
}

#[macro_export]
macro_rules! log_error {
    ($($arg:tt)*) => {{
        if $crate::logging::enabled($crate::logging::Level::Error) {
            $crate::logging::log(
                $crate::logging::Level::Error,
                module_path!(),
                file!(),
                line!(),
                format!($($arg)*),
            );
        }
    }};
}
