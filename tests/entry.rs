use std::process::Command;

#[test]
fn missing_display_is_reported_before_opening_a_sheet() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("new.paper");
    let run = Command::new(env!("CARGO_BIN_EXE_digital-paper"))
        .env_remove("DISPLAY")
        .env_remove("WAYLAND_DISPLAY")
        .env_remove("WAYLAND_SOCKET")
        .arg(&path)
        .output()
        .unwrap();
    assert!(!run.status.success());
    let error = String::from_utf8(run.stderr).unwrap();
    assert!(error.contains("Wayland or X11"));
    assert!(!error.contains("panicked"));
    assert!(!path.exists());
}
