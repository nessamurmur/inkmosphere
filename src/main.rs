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
        [subcommand] if subcommand == "mcp" => {
            mcp::serve_shared(io::stdin().lock(), io::stdout().lock())?;
            return Ok(());
        }
        [subcommand, dir] if subcommand == "mcp" => {
            mcp::serve(Path::new(dir), io::stdin().lock(), io::stdout().lock())?;
            return Ok(());
        }
        [] => (default_sheet()?, Mode::Codex(env::current_exe()?)),
        [flag] if flag == "--chat" => (default_sheet()?, Mode::Chat),
        [flag, path] if flag == "--chat" => (PathBuf::from(path), Mode::Chat),
        [flag] if flag == "--help" => {
            println!(
                "Inkmosphere\n  inkmosphere [--chat] [sheet.paper]\n  inkmosphere mcp [request-directory]\n  inkmosphere --handoff <directory> <sheet.paper>\n\nRight-click or Ctrl+Enter shares. Ctrl+Shift+C copies a PNG. Esc cancels.\nMiddle-drag pans. Scroll zooms. F fits all ink. Home resets the view.\nR then drag selects a region. L then circle one line and write a note.\nShift+left-click erases one stroke. Ctrl+Z undoes. Ctrl+Shift+Z redoes.\nCtrl+K keeps a preview. Esc discards it.\n--chat sends a circled request to the clipboard for your current coding chat."
            );
            return Ok(());
        }
        [path] if path.as_encoded_bytes().starts_with(b"-") => {
            return Err("Unknown option. See inkmosphere --help".into());
        }
        [path] => (PathBuf::from(path), Mode::Codex(env::current_exe()?)),
        [flag, dir, path] if flag == "--handoff" => {
            (PathBuf::from(path), Mode::Handoff(dir.into()))
        }
        _ => return Err("See inkmosphere --help".into()),
    };
    if ["WAYLAND_DISPLAY", "WAYLAND_SOCKET", "DISPLAY"]
        .iter()
        .all(|name| env::var_os(name).is_none_or(|value| value.is_empty()))
    {
        return Err("Open Inkmosphere in a Wayland or X11 desktop session.".into());
    }
    eprintln!("Inkmosphere • Right-click shares. Ctrl+Shift+C copies a PNG. Esc cancels.");
    eprintln!("Middle-drag pans. Scroll zooms. F fits the ink. Run with --help for more.");
    eprintln!("Shift+left-click erases one stroke. Ctrl+Z undoes. Ctrl+Shift+Z redoes.");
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
    .title("Inkmosphere")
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
