use std::{
    env, fs, io,
    os::unix::fs::DirBuilderExt,
    path::{Path, PathBuf},
};

const APP: &str = "digital-paper";

fn directory(variable: &str, fallback: &str) -> io::Result<PathBuf> {
    env::var_os(variable)
        .filter(|p| Path::new(p).is_absolute())
        .map(PathBuf::from)
        .or_else(|| {
            env::var_os("HOME")
                .filter(|p| Path::new(p).is_absolute())
                .map(|p| PathBuf::from(p).join(fallback))
        })
        .ok_or_else(|| io::Error::other("Specify a paper path."))
}

pub fn name(value: &str) -> io::Result<&str> {
    let value = value.trim();
    if value.is_empty() || value.chars().count() > 80 || value.contains(char::is_control) {
        return Err(io::Error::other("Use a paper name of 1 to 80 characters."));
    }
    Ok(value)
}

pub fn key(value: &str) -> io::Result<&str> {
    if value.len() != 64
        || !value
            .bytes()
            .all(|b| b.is_ascii_hexdigit() && !b.is_ascii_uppercase())
    {
        return Err(io::Error::other(
            "Invalid paper key. Reopen /paper in the original chat.",
        ));
    }
    Ok(value)
}

pub fn root() -> io::Result<PathBuf> {
    Ok(directory("XDG_DATA_HOME", ".local/share")?.join(APP))
}

pub(crate) fn local_name(value: &str) -> io::Result<&str> {
    let value = name(value)?;
    if value.contains('/') || value.len() > 240 {
        return Err(io::Error::other(
            "Choose a short paper name without a slash.",
        ));
    }
    Ok(value)
}

pub(crate) fn list(root: &Path) -> io::Result<Vec<String>> {
    let dir = root.join("named");
    if !dir.try_exists()? {
        return Ok(Vec::new());
    }
    let mut titles = Vec::new();
    for item in fs::read_dir(dir)? {
        let item = item?;
        if item.file_type()?.is_file()
            && let Some(title) = item
                .file_name()
                .to_str()
                .and_then(|s| s.strip_suffix(".paper"))
            && !title.is_empty()
        {
            titles.push(title.to_owned());
        }
    }
    titles.sort();
    Ok(titles)
}

pub fn local(root: &Path, title: Option<&str>, link: Option<&str>) -> io::Result<PathBuf> {
    let relative = match (link, title) {
        (Some(id), _) => Path::new("linked").join(key(id)?).join("page.paper"),
        (None, Some(name)) => Path::new("named").join(format!("{}.paper", local_name(name)?)),
        (None, None) => PathBuf::from("page.paper"),
    };
    let path = root.join(&relative);
    fs::DirBuilder::new()
        .recursive(true)
        .mode(0o700)
        .create(path.parent().unwrap())?;
    if path.is_symlink() || path.parent().unwrap().is_symlink() {
        return Err(io::Error::other(
            "Choose a local paper rather than a file link.",
        ));
    }
    if title.is_none() && !path.try_exists()? {
        let old = directory("XDG_CONFIG_HOME", ".config")?.join("Inkmosphere/sheets");
        import(&old.join(relative), &path)?;
    }
    Ok(path)
}

pub(crate) fn copy(old: &Path, path: &Path) -> io::Result<()> {
    let mut copy = tempfile::NamedTempFile::new_in(path.parent().unwrap())?;
    io::copy(&mut fs::File::open(old)?, &mut copy)?;
    copy.as_file().sync_all()?;
    copy.persist_noclobber(path).map_err(|e| e.error)?;
    Ok(())
}

// Copy the old journal once. Reopening or recovering a truncated final
// record must never change the portable app's copy.
fn import(old: &Path, path: &Path) -> io::Result<()> {
    match old.symlink_metadata() {
        Err(err) if err.kind() == io::ErrorKind::NotFound => return Ok(()),
        Err(err) => return Err(err),
        Ok(meta) if !meta.is_file() => {
            return Err(io::Error::other("Expected a regular paper file."));
        }
        Ok(_) => {}
    }
    match copy(old, path) {
        Err(e) if e.kind() == io::ErrorKind::AlreadyExists => Ok(()),
        result => result,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::paper::{Change, Event, Point};
    use crate::sheet::Sheet;

    #[test]
    fn titles_are_local_names_not_paths_or_conversation_ids() -> io::Result<()> {
        let dir = tempfile::tempdir()?;
        for bad in ["", "   ", "a/b", "../elsewhere", "/tmp", "two\nlines"] {
            assert!(local(dir.path(), Some(bad), None).is_err());
        }
        let name = "Café API";
        let file = local(dir.path(), Some(name), None)?;
        fs::write(&file, b"original")?;
        assert_eq!(list(dir.path())?, vec![name]);
        assert!(copy(&file, &file).is_err());
        assert_eq!(fs::read(&file)?, b"original");
        let linked = local(dir.path(), Some(name), Some(&"b".repeat(64)))?;
        assert_ne!(file, linked);
        assert!(!linked.to_string_lossy().contains(name));
        Ok(())
    }

    #[test]
    fn import_preserves_old_ink_and_never_overwrites_new_edits() -> io::Result<()> {
        let dir = tempfile::tempdir()?;
        let old = dir.path().join("original.paper");
        let new = dir.path().join("local.paper");
        let draw = || Change::Draw {
            points: vec![Point(50, 60)],
        };
        Sheet::open(&old)?.commit(Event::new(0, draw()))?;
        let before = fs::read(&old)?;
        import(&old, &new)?;
        assert_eq!(fs::read(&new)?, before);
        Sheet::open(&new)?.commit(Event::new(1, draw()))?;
        import(&old, &new)?;
        assert_eq!(Sheet::open(&new)?.paper().revision(), 2);
        assert_eq!(fs::read(&old)?, before);
        Ok(())
    }
}
