use std::{
    env, fs,
    io::Write,
    os::unix::fs::{OpenOptionsExt, PermissionsExt},
    path::Path,
    process::Command,
};

fn executable(path: &Path, body: &str) {
    let mut file = fs::OpenOptions::new()
        .create_new(true)
        .write(true)
        .mode(0o700)
        .open(path)
        .unwrap();
    writeln!(file, "#!/bin/sh\nset -eu\n{body}").unwrap();
}

// A separate test process keeps PATH private, even when other tests run in parallel.
pub fn isolated(test: impl FnOnce()) {
    let runner = env::current_exe().unwrap();
    if env::var_os("PAPER_TEST_RUNNER").as_deref() == Some(runner.as_os_str()) {
        assert_eq!(
            env::temp_dir().parent().unwrap(),
            Path::new(&env::var_os("PATH").unwrap())
        );
        let mut args = env::args().skip_while(|s| s != "--");
        if args.next().is_some() {
            peer(args.collect());
        } else {
            test();
        }
        return;
    }

    let bin = tempfile::tempdir().unwrap();
    for tool in ["dirname", "erl"] {
        executable(
            &bin.path().join(tool),
            &format!(r#"PATH="$PAPER_TEST_PATH" exec {tool} "$@""#),
        );
    }
    let temp = bin.path().join("requests with \"quotes\"");
    fs::create_dir(&temp).unwrap();
    let thread = std::thread::current();
    let name = thread.name().unwrap();
    let status = Command::new(&runner)
        .args(["--exact", name, "--nocapture"])
        .env("PAPER_TEST_RUNNER", &runner)
        .env("PAPER_TEST_CASE", name)
        .env("PAPER_TEST_PATH", env::var_os("PATH").unwrap())
        .env("PATH", bin.path())
        .env("TMPDIR", temp)
        .status()
        .unwrap();
    assert!(status.success());
}

pub fn install() {
    executable(
        &Path::new(&env::var_os("PATH").unwrap()).join("codex"),
        r#"exec "$PAPER_TEST_RUNNER" --exact "$PAPER_TEST_CASE" --nocapture -- "$@""#,
    );
}

fn peer(args: Vec<String>) {
    assert_eq!(args[0], "exec");
    assert!(args.iter().any(|arg| arg == "--ephemeral"));
    assert!(
        args.windows(2)
            .any(|pair| pair == ["--sandbox", "read-only"])
    );
    assert!(
        args.windows(2)
            .any(|pair| pair == ["--disable", "shell_tool"])
    );
    let config: toml::Table = args
        .windows(2)
        .filter(|pair| pair[0] == "-c")
        .map(|pair| pair[1].as_str())
        .collect::<Vec<_>>()
        .join("\n")
        .parse()
        .unwrap();
    assert_eq!(config["web_search"].as_str(), Some("disabled"));
    let server = &config["mcp_servers"]["digital_paper"];
    assert_eq!(server["required"].as_bool(), Some(true));
    assert_eq!(server["command"].as_str(), Some(super::BINARY));
    let args = server["args"].as_array().unwrap();
    assert_eq!(args.len(), 2);
    assert_eq!(args[0].as_str(), Some("mcp"));
    let dir = Path::new(args[1].as_str().unwrap());
    assert_eq!(dir.parent().unwrap(), env::temp_dir());
    assert_eq!(fs::metadata(dir).unwrap().permissions().mode() & 0o077, 0);

    let image = fs::read(dir.join("selection.json")).unwrap();
    let first = env::temp_dir().join("first-request");
    if !first.exists() {
        fs::write(first, image).unwrap();
        std::process::exit(1);
    }
    assert!(
        fs::read(first).unwrap() == image,
        "Retry changed the selection"
    );
    super::deterministic_proposal(dir, 1, "animate_left_to_right");
}
