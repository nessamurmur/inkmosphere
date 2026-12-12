use crate::{paper::StrokeId, selection::Selection};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::{
    fs,
    io::{self, BufRead, Write},
    path::Path,
};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Action {
    AnimateLeftToRight,
    Unclear,
    Unsupported,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Proposal {
    pub revision: u32,
    pub stroke_id: StrokeId,
    pub action: Action,
}

impl Proposal {
    pub fn check(&self, revision: u32, target: StrokeId) -> Result<(), &'static str> {
        if self.revision != revision {
            return Err("This selection is out of date. Send a fresh one.");
        }
        if self.stroke_id != target {
            return Err("The proposed line is outside the selection.");
        }
        Ok(())
    }
}

fn tools() -> Value {
    json!({"tools":[
        {
            "name": "read_selection",
            "description": "Read this explicitly sent crop. The dark line is the target, teal marks the selection, and blue ink is the handwritten instruction.",
            "inputSchema": {"type":"object","properties":{},"additionalProperties":false},
            "outputSchema": {
                "type":"object","required":["revision","stroke_ids"],
                "properties":{
                    "revision":{"type":"integer","minimum":1},
                    "stroke_ids":{"type":"array","items":{"type":"integer","minimum":1},"minItems":1,"maxItems":1}
                }
            }
        },
        {
            "name": "propose_edit",
            "description": "Offer one typed preview for the line returned by read_selection. Only propose animation on a clear matching request. Choose unclear or unsupported otherwise. The user alone can keep a preview.",
            "inputSchema": {
                "type":"object","required":["revision","stroke_id","action"],"additionalProperties":false,
                "properties":{
                    "revision":{"type":"integer","minimum":1},
                    "stroke_id":{"type":"integer","minimum":1},
                    "action":{"type":"string","enum":["animate_left_to_right","unclear","unsupported"]}
                }
            }
        }
    ]})
}

fn message(text: &str, error: bool) -> Value {
    json!({"content":[{"type":"text","text":text}],"isError":error})
}

fn propose(dir: &Path, selection: &Selection, args: Value) -> Result<(), &'static str> {
    let edit: Proposal = serde_json::from_value(args).map_err(|_| "Expected a typed edit.")?;
    edit.check(selection.revision, selection.stroke_ids[0])?;
    let path = dir.join("proposal.json");
    let mut temp = tempfile::NamedTempFile::new_in(dir).map_err(|_| "Cannot stage proposal.")?;
    serde_json::to_writer(&mut temp, &edit).map_err(|_| "Cannot write proposal.")?;
    if temp.persist_noclobber(&path).is_err() {
        let prior: Proposal = fs::read(&path)
            .ok()
            .and_then(|b| serde_json::from_slice(&b).ok())
            .ok_or("Cannot read existing proposal.")?;
        if prior != edit {
            return Err("A different preview already exists.");
        }
    }
    Ok(())
}

fn call(
    dir: &Path,
    selection: &Selection,
    read: &mut bool,
    params: &Value,
) -> Result<Value, (i32, &'static str)> {
    let args = params
        .get("arguments")
        .cloned()
        .unwrap_or_else(|| json!({}));
    match params["name"].as_str() {
        Some("read_selection") if args == json!({}) => {
            *read = true;
            let data = json!({"revision":selection.revision,"stroke_ids":selection.stroke_ids});
            Ok(json!({
                "content":[
                    {"type":"text","text":data.to_string()},
                    {"type":"image","mimeType":"image/png","data":selection.png}
                ],
                "structuredContent": data,
                "isError": false
            }))
        }
        Some("propose_edit") if !*read => Ok(message("Read the selection first.", true)),
        Some("propose_edit") => Ok(match propose(dir, selection, args) {
            Ok(()) => message("Sent for preview. No ink changed.", false),
            Err(reason) => message(reason, true),
        }),
        _ => Err((-32602, "Unknown tool or invalid arguments")),
    }
}

fn error(id: &Value, code: i32, text: &str) -> Value {
    json!({"jsonrpc":"2.0","id":id,"error":{"code":code,"message":text}})
}

pub fn serve(dir: &Path, stdin: impl BufRead, mut stdout: impl Write) -> io::Result<()> {
    let selection: Selection = serde_json::from_slice(&fs::read(dir.join("selection.json"))?)?;
    let mut initialized = false;
    let mut read = false;
    for line in stdin.lines() {
        let request: Value = match serde_json::from_str(&line?) {
            Ok(r) => r,
            Err(_) => {
                writeln!(stdout, "{}", error(&Value::Null, -32700, "Parse error"))?;
                stdout.flush()?;
                continue;
            }
        };
        let id = &request["id"];
        let params = &request["params"];
        let method = request["method"].as_str();
        if request.get("id").is_none() && method.is_some_and(|m| m.starts_with("notifications/")) {
            continue;
        }
        let result = match method {
            _ if request["jsonrpc"] != "2.0" || !(id.is_string() || id.is_number()) => {
                Err((-32600, "Invalid request"))
            }
            Some("initialize") => {
                let version = params["protocolVersion"]
                    .as_str()
                    .filter(|v| {
                        ["2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"].contains(v)
                    })
                    .unwrap_or("2025-11-25");
                initialized = true;
                Ok(json!({
                    "protocolVersion": version,
                    "serverInfo":{"name":"digital-paper","version":env!("CARGO_PKG_VERSION")},
                    "capabilities":{"tools":{"listChanged":false}}
                }))
            }
            Some("ping") => Ok(json!({})),
            _ if !initialized => Err((-32002, "Initialize first")),
            Some("tools/list") => Ok(tools()),
            Some("tools/call") => call(dir, &selection, &mut read, params),
            _ => Err((-32601, "Method not found")),
        };
        let response = match result {
            Ok(value) => json!({"jsonrpc":"2.0","id":id,"result":value}),
            Err((code, detail)) => error(id, code, detail),
        };
        writeln!(stdout, "{response}")?;
        stdout.flush()?;
    }
    Ok(())
}
