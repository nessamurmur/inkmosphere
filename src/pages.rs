use sha2::{Digest, Sha256};
use std::{
    env, fs, io,
    os::unix::fs::DirBuilderExt,
    path::{Path, PathBuf},
};

const APP: &str = "digital-paper";

pub fn directory(variable: &str, fallback: &str) -> io::Result<PathBuf> {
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

pub fn local(title: Option<&str>, link: Option<&str>) -> io::Result<PathBuf> {
    let root = directory("XDG_DATA_HOME", ".local/share")?.join(APP);
    let old = directory("XDG_CONFIG_HOME", ".config")?.join("Inkmosphere/sheets");
    let relative = match (link, title) {
        (Some(id), _) => Path::new("linked").join(key(id)?).join("page.paper"),
        (None, Some(name)) => Path::new("named").join(format!("{:x}.paper", Sha256::digest(name))),
        (None, None) => PathBuf::from("page.paper"),
    };
    let path = root.join(&relative);
    fs::DirBuilder::new()
        .recursive(true)
        .mode(0o700)
        .create(path.parent().unwrap())?;
    if title.is_none() && !path.try_exists()? {
        import(&old.join(relative), &path)?;
    }
    Ok(path)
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
    let mut copy = tempfile::NamedTempFile::new_in(path.parent().unwrap())?;
    io::copy(&mut fs::File::open(old)?, &mut copy)?;
    copy.as_file().sync_all()?;
    match copy.persist_noclobber(path) {
        Ok(_) => Ok(()),
        Err(err) if err.error.kind() == io::ErrorKind::AlreadyExists => Ok(()),
        Err(err) => Err(err.error),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use digital_paper::paper::{Change, Event, Point};
    use digital_paper::sheet::Sheet;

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
