use digital_paper::{
    agent::Mode,
    mcp,
    ui::{App, SIZE},
};
use std::{
    env, fs, io,
    path::{Path, PathBuf},
};

fn default_sheet() -> io::Result<PathBuf> {
    let root = env::var_os("XDG_DATA_HOME")
        .map(PathBuf::from)
        .or_else(|| env::var_os("HOME").map(|p| PathBuf::from(p).join(".local/share")))
        .ok_or_else(|| io::Error::other("Specify a sheet path"))?
        .join("digital-paper");
    fs::create_dir_all(&root)?;
    Ok(root.join("page.paper"))
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<_> = env::args_os().skip(1).collect();
    let (path, mode) = match args.as_slice() {
        [subcommand, dir] if subcommand == "mcp" => {
            mcp::serve(Path::new(dir), io::stdin().lock(), io::stdout().lock())?;
            return Ok(());
        }
        [] => (default_sheet()?, Mode::Codex(env::current_exe()?)),
        [flag] if flag == "--help" => {
            println!(
                "digital-paper [sheet.paper]\ndigital-paper --handoff <directory> <sheet.paper>\ndigital-paper mcp <request-directory>"
            );
            return Ok(());
        }
        [path] if path.as_encoded_bytes().starts_with(b"-") => {
            return Err("Unknown option. See digital-paper --help".into());
        }
        [path] => (PathBuf::from(path), Mode::Codex(env::current_exe()?)),
        [flag, dir, path] if flag == "--handoff" => {
            (PathBuf::from(path), Mode::Handoff(dir.into()))
        }
        _ => return Err("See digital-paper --help".into()),
    };
    if ["WAYLAND_DISPLAY", "WAYLAND_SOCKET", "DISPLAY"]
        .iter()
        .all(|name| env::var_os(name).is_none_or(|value| value.is_empty()))
    {
        return Err("Open Digital Paper in a Wayland or X11 desktop session.".into());
    }
    iced::application(
        move || {
            App::open(&path, mode.clone()).unwrap_or_else(|e| {
                eprintln!("Cannot open {}: {e}", path.display());
                std::process::exit(1);
            })
        },
        App::update,
        App::view,
    )
    .title("Digital Paper")
    .theme(|_: &App| iced::Theme::Light)
    .subscription(App::subscription)
    .window(iced::window::Settings {
        size: SIZE,
        min_size: Some(iced::Size::new(480., 320.)),
        ..Default::default()
    })
    .antialiasing(true)
    .run()?;
    Ok(())
}
