mod pages;

use digital_paper::{
    agent::Mode,
    mcp,
    paper::{Change, Event, Point},
    sheet::Sheet,
    ui::{App, SIZE},
};
use std::{
    env, io,
    os::unix::process::CommandExt,
    path::{Path, PathBuf},
    process::Command,
};

const HELP: &str = "Inkmosphere
  inkmosphere                          Open your paper. A new page starts blank.
  inkmosphere --name NAME              Open a separate named paper.
  inkmosphere --chat [file.paper]      Draw and use your existing conversation.
  inkmosphere file.paper               Use standalone codex exec for circled requests.
  inkmosphere mcp [--desktop]          Serve shared snapshots over standard input.
  inkmosphere install [--project DIR]  Install this Linux package and optionally link OpenCode.
  inkmosphere unlink --project DIR     Remove this package's project link.
  inkmosphere --check                  Test a temporary journal without opening a window.

Shift+H shows shortcuts and pen gestures. F centers all ink.
Ctrl+Shift+C copies a PNG to paste into the chat you choose.
Ctrl+Enter shares with a linked chat or copies an MCP request for you to paste.
Use /paper or /paper NAME in OpenCode to link a window.";

fn check() -> io::Result<()> {
    let dir = tempfile::tempdir()?;
    let path = dir.path().join("check.paper");
    let mut sheet = Sheet::open(&path)?;
    sheet.commit(Event::new(
        0,
        Change::Draw {
            points: vec![Point(12, 34)],
        },
    ))?;
    drop(sheet);
    if Sheet::open(&path)?.paper().revision() != 1 {
        return Err(io::Error::other("The journal could not be reopened."));
    }
    println!(
        "Rust canvas and Gleam journal ready. Verified a temporary stroke and removed the test paper."
    );
    Ok(())
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<_> = env::args_os().skip(1).collect();
    let mut title = None;
    let mut link = None;
    let mut once = false;
    let (file, mode) = match args.as_slice() {
        [action, rest @ ..] if action == "install" || action == "unlink" => {
            let installer = env::current_exe()?.with_file_name("install.py");
            if !installer.is_file() {
                return Err("From a source checkout run python3 -IB scripts/install.py.".into());
            }
            let mut cmd = Command::new("python3");
            cmd.arg("-IB").arg(installer);
            if action == "unlink" {
                cmd.arg("--unlink");
            }
            return Err(cmd.args(rest).exec().into());
        }
        [flag] if flag == "--help" => {
            println!("{HELP}");
            return Ok(());
        }
        [flag] if flag == "--version" => {
            println!("Inkmosphere {}", env!("INKMOSPHERE_VERSION"));
            return Ok(());
        }
        [flag] if flag == "--check" => return Ok(check()?),
        [subcommand] if subcommand == "mcp" => {
            mcp::serve_shared(io::stdin().lock(), io::stdout().lock())?;
            return Ok(());
        }
        [subcommand, option] if subcommand == "mcp" && option == "--desktop" => {
            return Ok(mcp::serve_desktop()?);
        }
        [subcommand, dir] if subcommand == "mcp" => {
            mcp::serve(Path::new(dir), io::stdin().lock(), io::stdout().lock())?;
            return Ok(());
        }
        [] => (None, Mode::Chat),
        [flag] if flag == "--chat" => (None, Mode::Chat),
        [flag] if flag == "--receive" => {
            once = true;
            (None, Mode::Chat)
        }
        [flag, path] if flag == "--chat" => (Some(PathBuf::from(path)), Mode::Chat),
        [flag, name] if flag == "--name" => {
            title = Some(pages::name(name.to_str().unwrap_or_default())?);
            (None, Mode::Chat)
        }
        [flag, sub, id, extra @ ..] if flag == "--conversation" && sub == "--paper-key" => {
            link = Some(pages::key(id.to_str().unwrap_or_default())?);
            title = match extra {
                [] => None,
                [flag, name] if flag == "--name" => {
                    Some(pages::name(name.to_str().unwrap_or_default())?)
                }
                _ => return Err("Invalid linked paper options.".into()),
            };
            (None, Mode::Chat)
        }
        [flag, dir, path] if flag == "--handoff" => {
            (Some(PathBuf::from(path)), Mode::Handoff(dir.into()))
        }
        [path] if !path.as_encoded_bytes().starts_with(b"-") => {
            (Some(PathBuf::from(path)), Mode::Codex(env::current_exe()?))
        }
        _ => return Err("See inkmosphere --help".into()),
    };
    if ["WAYLAND_DISPLAY", "WAYLAND_SOCKET", "DISPLAY"]
        .iter()
        .all(|name| env::var_os(name).is_none_or(|value| value.is_empty()))
    {
        return Err("Open Inkmosphere in a Wayland or X11 desktop session.".into());
    }
    let path = match file {
        Some(path) => path,
        None => pages::local(title, link)?,
    };
    let caption = title.map(str::to_owned);
    let linked = (once || link.is_some()).then_some(once);
    let setting =
        pages::directory("XDG_DATA_HOME", ".local/share")?.join("digital-paper/pan-button");
    let window_title = title.map_or_else(|| "Inkmosphere".into(), |s| format!("{s} · Inkmosphere"));
    iced::application(
        move || {
            App::open(&path, mode.clone())
                .and_then(|mut app| {
                    app.configure(caption.clone(), setting.clone(), linked)?;
                    Ok(app)
                })
                .unwrap_or_else(|e| {
                    eprintln!("Cannot open {}: {e}", path.display());
                    std::process::exit(1);
                })
        },
        App::handle,
        App::view,
    )
    .title(move |_: &App| window_title.clone())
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
