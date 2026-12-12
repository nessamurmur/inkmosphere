use std::process::Command;

fn main() {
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
