use std::time::{SystemTime, UNIX_EPOCH};

use serde::Serialize;
use serde_json::Value;

#[derive(Serialize)]
struct Entry<'a, T> {
    kind: &'a str,
    at: f64,
    value: T,
}

pub(super) fn fatal(error: impl std::fmt::Display) -> ! {
    eprintln!("FOCUS_PROBE_ERROR {error}");
    std::process::exit(1)
}

pub(super) fn object<const N: usize>(fields: [(&str, Value); N]) -> Value {
    Value::Object(
        fields
            .into_iter()
            .map(|(key, value)| (key.to_owned(), value))
            .collect(),
    )
}

pub(super) fn record(kind: &str, value: impl Serialize) {
    let at = match SystemTime::now().duration_since(UNIX_EPOCH) {
        Ok(duration) => duration.as_secs_f64(),
        Err(error) => fatal(error),
    };
    let entry = Entry { kind, at, value };
    match serde_json::to_string(&entry) {
        Ok(line) => eprintln!("FOCUS_PROBE {line}"),
        Err(error) => fatal(error),
    }
}
