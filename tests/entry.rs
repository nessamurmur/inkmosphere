use std::process::Command;

#[test]
fn help_explains_the_local_sample_and_explicit_paste() {
    let run = Command::new(env!("CARGO_BIN_EXE_digital-paper"))
        .arg("--help")
        .output()
        .unwrap();
    assert!(run.status.success());
    let help = String::from_utf8(run.stdout).unwrap();
    for term in ["--sample", "Ctrl+Shift+C", "paste", "codex exec"] {
        assert!(help.contains(term), "Missing {term} in --help");
    }
}

#[test]
fn the_sample_does_not_write_ink_before_checking_for_a_display() {
    let dir = tempfile::tempdir().unwrap();
    let run = Command::new(env!("CARGO_BIN_EXE_digital-paper"))
        .env_remove("DISPLAY")
        .env_remove("WAYLAND_DISPLAY")
        .env_remove("WAYLAND_SOCKET")
        .env("XDG_DATA_HOME", dir.path())
        .arg("--sample")
        .output()
        .unwrap();
    assert!(!run.status.success());
    assert!(
        String::from_utf8(run.stderr)
            .unwrap()
            .contains("Wayland or X11")
    );
    assert!(!dir.path().join("digital-paper/sample.paper").exists());
}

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
