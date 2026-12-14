use serde_json::{Value, json};
use std::process::Command;

fn desktop() -> Command {
    let mut command = Command::new(env!("CARGO_BIN_EXE_digital-paper"));
    for display in ["DISPLAY", "WAYLAND_DISPLAY", "WAYLAND_SOCKET"] {
        command.env_remove(display);
    }
    command
}

#[test]
fn help_starts_with_our_own_paper() {
    let run = desktop().arg("--help").output().unwrap();
    assert!(run.status.success());
    let help = String::from_utf8(run.stdout).unwrap();
    assert!(!help.contains("sample"));
    for term in ["--name", "Shift+H", "Ctrl+Shift+C", "paste", "codex exec"] {
        assert!(help.contains(term), "Missing {term} in --help");
    }
    for option in ["--codex", "--claude-code", "--claude-desktop", "--project"] {
        assert!(help.contains(option), "Missing {option} in --help");
    }
}

#[test]
fn check_runs_the_worker_without_a_desktop_or_a_user_paper() {
    let dir = tempfile::tempdir().unwrap();
    let result = desktop()
        .args(["--check"])
        .env("XDG_DATA_HOME", dir.path())
        .env("XDG_CONFIG_HOME", dir.path())
        .output()
        .unwrap();
    assert!(
        result.status.success(),
        "{}",
        String::from_utf8_lossy(&result.stderr)
    );
    assert!(String::from_utf8_lossy(&result.stdout).contains("Gleam"));
    assert!(dir.path().read_dir().unwrap().next().is_none());
}

#[test]
fn product_version_matches_the_installer() {
    let version: serde_json::Value =
        serde_json::from_str(include_str!("../portable/host/version.json")).unwrap();
    let result = desktop().arg("--version").output().unwrap();
    assert!(result.status.success());
    assert_eq!(
        String::from_utf8_lossy(&result.stdout).trim(),
        format!("Inkmosphere {}", version["version"].as_str().unwrap())
    );
}

#[test]
fn missing_display_is_reported_before_opening_a_sheet() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("new.paper");
    let run = desktop().arg(&path).output().unwrap();
    assert!(!run.status.success());
    let error = String::from_utf8(run.stderr).unwrap();
    assert!(error.contains("Wayland or X11"));
    assert!(!error.contains("panicked"));
    assert!(!path.exists());
}

#[test]
fn invalid_link_never_falls_back_to_the_personal_page() {
    let dir = tempfile::tempdir().unwrap();
    for key in ["../other", "", &"z".repeat(64), &"A".repeat(64)] {
        let run = desktop()
            .env("XDG_DATA_HOME", dir.path())
            .env("XDG_CONFIG_HOME", dir.path())
            .args(["--conversation", "--paper-key", key])
            .output()
            .unwrap();
        assert!(!run.status.success());
        assert!(String::from_utf8_lossy(&run.stderr).contains("paper key"));
    }
    assert!(dir.path().read_dir().unwrap().next().is_none());
}

fn mcp_request(linked: bool, method: &str, params: Value) -> Value {
    use std::io::Write;
    use std::process::Stdio;
    let dir = tempfile::tempdir().unwrap();
    let mut cmd = desktop();
    cmd.arg("mcp").env("XDG_DATA_HOME", dir.path());
    if linked {
        cmd.arg("--desktop");
    }
    let mut child = cmd
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .spawn()
        .unwrap();
    let mut pipe = child.stdin.take().unwrap();
    for (id, method, params) in [(1, "initialize", json!({})), (2, method, params)] {
        let request = json!({"jsonrpc":"2.0","id":id,"method":method,"params":params});
        writeln!(pipe, "{request}").unwrap();
    }
    drop(pipe);
    let out = child.wait_with_output().unwrap();
    assert!(out.status.success());
    assert!(dir.path().read_dir().unwrap().next().is_none());
    let json = String::from_utf8(out.stdout).unwrap();
    let response: Value = serde_json::from_str(json.lines().last().unwrap()).unwrap();
    assert_eq!(response["id"], 2);
    response["result"].clone()
}

#[test]
fn opening_a_window_is_opt_in_and_never_part_of_discovery() {
    for linked in [false, true] {
        let list = mcp_request(linked, "tools/list", json!({}));
        let tools = list["tools"].as_array().unwrap();
        let open = tools.iter().find(|t| t["name"] == "open_paper");
        assert_eq!(open.is_some(), linked);
        if let Some(tool) = open {
            assert_eq!(tool["inputSchema"]["properties"]["name"]["type"], "string");
            assert!(tool["inputSchema"].get("required").is_none());
        }
    }
}

#[test]
fn desktop_chats_receive_the_image_alongside_its_metadata() {
    use digital_paper::{paper::StrokeId, selection::Selection, share::Share};

    let share = Share::line(Selection {
        revision: 7,
        stroke_ids: [StrokeId(6)],
        png: "drawing".into(),
    })
    .unwrap();
    let call = json!({"name":"read_sheet","arguments":{"share_id":share.id()}});
    let result = mcp_request(true, "tools/call", call);
    // Codex prefers structuredContent over the entire content list.
    assert!(result.get("structuredContent").is_none());
    let text = result["content"][0]["text"].as_str().unwrap();
    let info: Value = serde_json::from_str(text).unwrap();
    assert_eq!(info["revision"], 7);
    assert!(info["read_id"].is_string());
    assert_eq!(result["content"][1]["type"], "image");
    assert_eq!(result["content"][1]["data"], "drawing");
}

#[test]
fn invalid_desktop_requests_never_open_a_personal_paper() {
    for arguments in [
        json!({"name": ""}),
        json!({"name": "../Planning"}),
        json!({"name": 2}),
        json!({"name": "Planning", "path": "other.paper"}),
    ] {
        let call = json!({"name":"open_paper","arguments":arguments});
        let result = mcp_request(true, "tools/call", call);
        assert_eq!(result["isError"], true);
    }
}
