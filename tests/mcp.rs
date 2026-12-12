use digital_paper::{
    agent::{Mode, Pending},
    mcp::{Action, Proposal},
    paper::StrokeId,
    selection::Selection,
};
use serde_json::{Value, json};
use std::{
    fs,
    io::Write,
    os::unix::fs::PermissionsExt,
    process::{Command, Stdio},
};

fn call(id: u32, tool: &str, args: Value) -> Value {
    json!({"jsonrpc":"2.0","id":id,"method":"tools/call","params":{"name":tool,"arguments":args}})
}

#[test]
fn stdio_rejects_wrong_ids_stale_revisions_and_executable_content() {
    let root = tempfile::tempdir().unwrap();
    let selection = Selection {
        revision: 7,
        stroke_ids: [StrokeId(3)],
        png: "test-image".into(),
    };
    let mut pending = Pending::send(&Mode::Handoff(root.path().into()), selection).unwrap();
    let path = fs::read_dir(root.path())
        .unwrap()
        .next()
        .unwrap()
        .unwrap()
        .path();
    assert_eq!(fs::metadata(&path).unwrap().permissions().mode() & 0o077, 0);
    assert!(pending.poll().unwrap().is_none());
    let mut server = Command::new(env!("CARGO_BIN_EXE_digital-paper"))
        .arg("mcp")
        .arg(&path)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .spawn()
        .unwrap();
    let edit = json!({"revision":7,"stroke_id":3,"action":"animate_left_to_right"});
    let requests = [
        json!({"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"test","version":"1"}}}),
        json!({"jsonrpc":"2.0","method":"notifications/initialized"}),
        json!({"jsonrpc":"2.0","id":2,"method":"tools/list"}),
        call(3, "propose_edit", edit.clone()),
        call(4, "read_selection", json!({})),
        call(
            5,
            "propose_edit",
            json!({"revision":6,"stroke_id":3,"action":"animate_left_to_right"}),
        ),
        call(
            6,
            "propose_edit",
            json!({"revision":7,"stroke_id":4,"action":"animate_left_to_right"}),
        ),
        call(
            7,
            "propose_edit",
            json!({"revision":7,"stroke_id":3,"action":"animate_left_to_right","code":"forbidden"}),
        ),
        call(
            8,
            "propose_edit",
            json!({"revision":7,"stroke_id":3,"action":"rewrite"}),
        ),
        call(9, "propose_edit", edit.clone()),
        call(10, "propose_edit", edit),
        call(
            11,
            "propose_edit",
            json!({"revision":7,"stroke_id":3,"action":"unsupported"}),
        ),
        call(12, "keep", json!({})),
    ];
    for request in requests {
        writeln!(server.stdin.as_mut().unwrap(), "{request}").unwrap();
    }
    let output = server.wait_with_output().unwrap();
    assert!(output.status.success());
    let replies: Vec<Value> = String::from_utf8(output.stdout)
        .unwrap()
        .lines()
        .map(|s| serde_json::from_str(s).unwrap())
        .collect();
    assert_eq!(replies.len(), 12);
    assert_eq!(replies[0]["result"]["protocolVersion"], "2025-11-25");
    let names: Vec<_> = replies[1]["result"]["tools"]
        .as_array()
        .unwrap()
        .iter()
        .map(|t| t["name"].as_str().unwrap())
        .collect();
    assert_eq!(names, ["read_selection", "propose_edit"]);
    assert_eq!(
        replies[3]["result"]["structuredContent"],
        json!({"stroke_ids":[3],"revision":7})
    );
    assert_eq!(replies[3]["result"]["content"][1]["mimeType"], "image/png");
    for id in [3, 5, 6, 7, 8, 11] {
        assert_eq!(replies[id - 1]["result"]["isError"], true, "request {id}");
    }
    for id in [9, 10] {
        assert_eq!(replies[id - 1]["result"]["isError"], false);
    }
    assert_eq!(replies[11]["error"]["code"], -32602);
    assert_eq!(
        pending.poll().unwrap(),
        Some(Proposal {
            revision: 7,
            stroke_id: StrokeId(3),
            action: Action::AnimateLeftToRight
        })
    );
    drop(pending);
    assert!(!path.exists());
}
