use std::process::Command;

fn main() {
    let release: serde_json::Value =
        serde_json::from_str(include_str!("portable/host/version.json")).unwrap();
    println!("cargo:rerun-if-changed=portable/host/version.json");
    println!(
        "cargo:rustc-env=INKMOSPHERE_VERSION={}",
        release["version"].as_str().unwrap()
    );
    for source in ["sheet/src", "sheet/gleam.toml", "sheet/manifest.toml"] {
        println!("cargo:rerun-if-changed={source}");
    }
    let status = Command::new("gleam")
        .current_dir("sheet")
        .args(["export", "erlang-shipment"])
        .status()
        .expect("Install Gleam and Erlang/OTP 27 or newer to build Digital Paper");
    assert!(status.success(), "Could not build the sheet process");
}
