use digital_paper::{
    agent::Mode,
    mcp,
    paper::{Change, Event, Point},
    sheet::Sheet,
    ui::{App, SIZE},
};
use std::{
    env, fs, io,
    path::{Path, PathBuf},
};

fn data_file(name: &str) -> io::Result<PathBuf> {
    let root = env::var_os("XDG_DATA_HOME")
        .filter(|path| Path::new(path).is_absolute())
        .map(PathBuf::from)
        .or_else(|| {
            env::var_os("HOME")
                .filter(|p| !p.is_empty())
                .map(|p| PathBuf::from(p).join(".local/share"))
        })
        .ok_or_else(|| io::Error::other("Specify a sheet path"))?
        .join("digital-paper");
    fs::create_dir_all(&root)?;
    Ok(root.join(name))
}

// Use the regular journal writer. A crash during setup must never leave a half-drawn
// sample in place or overwrite a sample the user has edited (even a blank one).
fn prepare_sample(path: &Path) -> io::Result<()> {
    if path.try_exists()? {
        return Ok(());
    }
    let file = tempfile::NamedTempFile::new_in(path.parent().unwrap())?;
    {
        let mut sheet = Sheet::open(file.path())?;
        for line in include_str!("../examples/workflow.txt").lines() {
            let coords: Vec<i32> = line
                .split_whitespace()
                .map(|s| s.parse().expect("sample coordinate"))
                .collect();
            let (pairs, remainder) = coords.as_chunks::<2>();
            assert!(remainder.is_empty(), "incomplete sample point");
            let points = pairs.iter().map(|&[x, y]| Point(x, y)).collect();
            sheet.commit(Event::new(
                sheet.paper().revision(),
                Change::Draw { points },
            ))?;
        }
    }
    match file.persist_noclobber(path) {
        Ok(_) => Ok(()),
        Err(e) if e.error.kind() == io::ErrorKind::AlreadyExists => Ok(()),
        Err(e) => Err(e.error),
    }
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
        [] => (data_file("page.paper")?, Mode::Codex(env::current_exe()?)),
        [flag] if flag == "--sample" => (data_file("sample.paper")?, Mode::Chat),
        [flag] if flag == "--chat" => (data_file("page.paper")?, Mode::Chat),
        [flag, path] if flag == "--chat" => (PathBuf::from(path), Mode::Chat),
        [flag] if flag == "--help" => {
            println!(
                "Inkmosphere
  inkmosphere --sample                 Open an editable example. No login needed.
  inkmosphere --chat [sheet.paper]     Draw and use your existing conversation.
  inkmosphere [sheet.paper]            Use standalone codex exec for circled requests.
  inkmosphere mcp [request-directory]
  inkmosphere --handoff <directory> <sheet.paper>

Ctrl+Shift+C copies a PNG. Switch to your chosen chat and paste it there.
For connected MCP clients, right-click or Ctrl+Enter copies a request.
In --sample and --chat you always choose the chat and submit the message.
Middle-drag pans. Scroll zooms. F fits all ink. Home resets the view.
R then drag selects a region. L then circle one line and write a note.
Shift+left-click erases one stroke. Ctrl+Z undoes. Ctrl+Shift+Z redoes.
Ctrl+K keeps a preview. Esc cancels. See START-HERE.md for setup."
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
    if args.first().is_some_and(|arg| arg == "--sample") {
        prepare_sample(&path)?;
        eprintln!("This example saves your edits separately. Use --chat for your own page.");
    }
    eprintln!("Inkmosphere • Ctrl+Shift+C copies a PNG. Paste it into the chat you choose.");
    eprintln!("Right-click copies a sheet request for MCP. R then drag limits the area.");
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

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sample_reopens_edited_and_never_reseeds_an_empty_sheet() -> io::Result<()> {
        let dir = tempfile::tempdir()?;
        let path = dir.path().join("local sample.paper");
        prepare_sample(&path)?;
        {
            let mut sheet = Sheet::open(&path)?;
            assert_eq!(sheet.paper().revision(), 47);
            assert_eq!(
                sheet.paper().strokes().map(|(_, s)| s.len()).sum::<usize>(),
                491
            );
            while let Some(undo) = sheet.paper().undo() {
                sheet.commit(Event::new(sheet.paper().revision(), undo))?;
            }
        }
        let empty = fs::read(&path)?;
        prepare_sample(&path)?;
        assert_eq!(fs::read(&path)?, empty);
        let sheet = Sheet::open(&path)?;
        assert_eq!(sheet.paper().strokes().count(), 0);
        assert!(sheet.paper().redo().is_some());
        Ok(())
    }
}
