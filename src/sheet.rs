use crate::paper::{Event, Paper};
use serde::Deserialize;
use std::fs::{File, OpenOptions};
use std::io::{self, BufRead, BufReader, Write};
use std::os::unix::fs::OpenOptionsExt;
use std::path::{Path, PathBuf};
use std::process::{Child, ChildStdout, Command, Stdio};

fn entrypoint() -> io::Result<PathBuf> {
    if option_env!("INKMOSPHERE_PORTABLE").is_some() {
        Ok(std::env::current_exe()?
            .with_file_name("runtime")
            .join("sheet.sh"))
    } else {
        Ok(Path::new(env!("CARGO_MANIFEST_DIR")).join("sheet/build/erlang-shipment/entrypoint.sh"))
    }
}

#[derive(Deserialize)]
#[serde(untagged, deny_unknown_fields)]
enum Reply {
    Snapshot { events: Vec<Event> },
    Accepted { revision: u32 },
    Rejected { error: String },
}

struct Worker {
    beam: Child,
    replies: BufReader<ChildStdout>,
}

impl Worker {
    fn start(path: &Path) -> io::Result<(Self, Paper)> {
        let mut beam = Command::new(entrypoint()?)
            .arg("run")
            .env("PAPER_LOG_PATH", path)
            .env("ERL_CRASH_DUMP", "/dev/null")
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .spawn()?;
        let replies = BufReader::new(beam.stdout.take().unwrap());
        let mut worker = Self { beam, replies };
        let Reply::Snapshot { events } = worker.exchange(br#""snapshot""#)? else {
            return Err(io::Error::other("The sheet did not return its history"));
        };
        let paper = Paper::replay(events).map_err(|_| io::Error::other("Invalid sheet history"))?;
        Ok((worker, paper))
    }

    fn exchange(&mut self, line: &[u8]) -> io::Result<Reply> {
        let stdin = self
            .beam
            .stdin
            .as_mut()
            .ok_or_else(|| io::Error::other("The sheet input closed"))?;
        stdin.write_all(line)?;
        stdin.write_all(b"\n")?;
        let mut raw = String::new();
        if self.replies.read_line(&mut raw)? == 0 {
            return Err(io::Error::other("The sheet process exited"));
        }
        Ok(serde_json::from_str(&raw)?)
    }
}

impl Drop for Worker {
    fn drop(&mut self) {
        let _ = self.beam.kill();
        let _ = self.beam.wait();
    }
}

pub struct Sheet {
    worker: Worker,
    paper: Paper,
    path: PathBuf,
    // Drop the worker before releasing the writer lock.
    _lock: WriterLock,
}

struct WriterLock(File);

impl Drop for WriterLock {
    fn drop(&mut self) {
        // Closing one descriptor may leave the lock held by a duplicate in
        // a concurrently starting child process until that child calls exec.
        let _ = self.0.unlock();
    }
}

impl Sheet {
    pub fn open(path: &Path) -> io::Result<Self> {
        let lock = OpenOptions::new()
            .create(true)
            .append(true)
            .mode(0o600)
            .open(path)?;
        lock.try_lock()
            .map_err(|e| io::Error::other(format!("Cannot lock sheet: {e}")))?;
        let lock = WriterLock(lock);
        let path = path.canonicalize()?;
        let (worker, paper) = Worker::start(&path)?;
        Ok(Self {
            worker,
            paper,
            path,
            _lock: lock,
        })
    }

    pub(crate) fn path(&self) -> &Path {
        &self.path
    }

    pub fn paper(&self) -> &Paper {
        &self.paper
    }

    pub fn commit(&mut self, event: Event) -> io::Result<u32> {
        let bytes = serde_json::to_vec(&event)?;
        let reply = match self.worker.exchange(&bytes) {
            Ok(reply) => reply,
            Err(_) => {
                // The first write may already be durable. Reuse the same ID.
                let _ = self.worker.beam.kill();
                let _ = self.worker.beam.wait();
                (self.worker, self.paper) = Worker::start(&self.path)?;
                self.worker.exchange(&bytes)?
            }
        };
        match reply {
            Reply::Accepted { revision } => {
                let applied = self
                    .paper
                    .apply(event)
                    .map_err(|_| io::Error::other("Invalid acknowledgement"))?;
                if applied != revision {
                    return Err(io::Error::other("Revision mismatch"));
                }
                Ok(revision)
            }
            Reply::Rejected { error } => Err(io::Error::other(error)),
            Reply::Snapshot { .. } => Err(io::Error::other("Expected a commit acknowledgement")),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::paper::{Change, Point, StrokeId};

    #[test]
    fn closing_a_sheet_releases_its_lock_even_with_a_duplicate_descriptor() -> io::Result<()> {
        let dir = tempfile::tempdir()?;
        let path = dir.path().join("reopen.paper");
        let sheet = Sheet::open(&path)?;
        // A concurrent process launch can hold a duplicate until exec.
        let _inherited = sheet._lock.0.try_clone()?;
        drop(sheet);
        Sheet::open(&path)?;
        Ok(())
    }

    #[test]
    fn kill_beam_and_retry_kept_edit() -> io::Result<()> {
        let dir = tempfile::tempdir()?;
        let path = dir.path().join("example.paper");
        let mut sheet = Sheet::open(&path)?;
        assert!(Sheet::open(&path).is_err());
        for (base, y) in [(0, 90), (1, 350)] {
            sheet.commit(Event::new(
                base,
                Change::Draw {
                    points: vec![Point(600, y), Point(70, y + 10)],
                },
            ))?;
        }
        let original = sheet.paper().clone();
        let edit = Change::Animate {
            stroke_id: StrokeId(1),
        };
        assert_eq!(
            sheet
                .commit(Event::new(1, edit.clone()))
                .unwrap_err()
                .to_string(),
            "stale"
        );
        let keep = Event::new(2, edit);
        assert_eq!(sheet.commit(keep.clone())?, 3);
        let before = sheet.worker.beam.id();
        sheet.worker.beam.kill()?;
        sheet.worker.beam.wait()?;
        assert_eq!(sheet.commit(keep.clone())?, 3);
        assert_ne!(sheet.worker.beam.id(), before);
        assert_eq!(sheet.paper().revision(), 3);
        assert_eq!(sheet.paper().animation().unwrap().target, StrokeId(1));
        assert!(sheet.paper().strokes().eq(original.strokes()));
        assert_eq!(std::fs::read_to_string(&path)?.lines().count(), 3);
        println!(
            "Killed BEAM {before}, reopened on {}, retry acknowledged revision 3 with three records",
            sheet.worker.beam.id()
        );

        let undo = Event::new(3, Change::Undo { animation: 3 });
        assert_eq!(sheet.commit(undo.clone())?, 4);
        drop(sheet);
        OpenOptions::new()
            .append(true)
            .open(&path)?
            .write_all(b"partial")?;
        let mut reopened = Sheet::open(&path)?;
        assert_eq!(reopened.commit(keep)?, 3);
        assert_eq!(reopened.commit(undo)?, 4);
        assert_eq!(reopened.paper().revision(), 4);
        assert!(reopened.paper().animation().is_none());
        assert!(reopened.paper().strokes().eq(original.strokes()));
        let log = std::fs::read_to_string(&path)?;
        assert_eq!(log.lines().count(), 4);
        assert!(log.ends_with('\n'));
        Ok(())
    }

    #[test]
    fn retry_after_synced_keep_with_a_lost_acknowledgement() -> io::Result<()> {
        use crate::paper::Motion;
        for motion in [Motion::Reveal, Motion::ArrowRight] {
            retry_lost_ack(motion)?;
        }
        Ok(())
    }

    fn retry_lost_ack(motion: crate::paper::Motion) -> io::Result<()> {
        let dir = tempfile::tempdir()?;
        let path = dir.path().join("lost-ack.paper");
        let mut sheet = Sheet::open(&path)?;
        for base in 0..2 {
            let y = 100 * base as i32;
            sheet.commit(Event::new(
                base,
                Change::Draw {
                    points: vec![Point(10, y), Point(60, y)],
                },
            ))?;
        }
        let original = sheet.paper().clone();
        crash_and_retry(&mut sheet, Event::new(2, motion.change(StrokeId(1))))?;
        assert_eq!(sheet.paper().animation().unwrap().target, StrokeId(1));
        assert!(sheet.paper().strokes().eq(original.strokes()));
        assert_eq!(sheet.paper().animation().unwrap().motion, motion);
        Ok(())
    }

    #[test]
    fn retry_after_synced_erase_undo_and_redo() -> io::Result<()> {
        let dir = tempfile::tempdir()?;
        let path = dir.path().join("corrections.paper");
        let mut sheet = Sheet::open(&path)?;
        for base in 0..2 {
            let y = 40 + 100 * base as i32;
            sheet.commit(Event::new(
                base,
                Change::Draw {
                    points: vec![Point(-400, y), Point(-310, y + 5)],
                },
            ))?;
        }
        let original = sheet.paper().clone();
        let erase = Event::new(
            2,
            Change::Erase {
                stroke_id: StrokeId(1),
            },
        );
        crash_and_retry(&mut sheet, erase.clone())?;
        let undo = Event::new(3, sheet.paper().undo().unwrap());
        crash_and_retry(&mut sheet, undo.clone())?;
        assert!(sheet.paper().strokes().eq(original.strokes()));
        drop(sheet);
        let mut sheet = Sheet::open(&path)?;
        let redo = Event::new(4, sheet.paper().redo().unwrap());
        crash_and_retry(&mut sheet, redo)?;
        let bytes = std::fs::read(&path)?;
        drop(sheet);
        let mut sheet = Sheet::open(&path)?;
        assert_eq!(sheet.commit(erase)?, 3);
        assert_eq!(sheet.commit(undo)?, 4);
        assert!(sheet.paper().stroke(StrokeId(1)).is_none());
        assert_eq!(
            sheet.paper().stroke(StrokeId(2)),
            original.stroke(StrokeId(2))
        );
        assert_eq!(std::fs::read(path)?, bytes);
        Ok(())
    }

    fn crash_and_retry(sheet: &mut Sheet, event: Event) -> io::Result<()> {
        let original = sheet.paper().clone();
        let revision = event.base + 1;
        // Wait until the real worker has synced the record and sent its reply.
        // Kill it before the application consumes the reply or updates its view.
        let stdin = sheet.worker.beam.stdin.as_mut().unwrap();
        serde_json::to_writer(&mut *stdin, &event)?;
        stdin.write_all(b"\n")?;
        assert!(!sheet.worker.replies.fill_buf()?.is_empty());
        let durable = std::fs::read(&sheet.path)?;
        assert_eq!(durable.lines().count(), revision as usize);
        assert_eq!(sheet.paper(), &original);
        sheet.worker.beam.kill()?;
        sheet.worker.beam.wait()?;
        assert_eq!(sheet.commit(event.clone())?, revision);
        assert_eq!(sheet.paper().revision(), revision);
        assert_eq!(std::fs::read(&sheet.path)?, durable);
        println!(
            "{:?} synced once after a lost acknowledgement at revision {revision}.",
            event.change
        );
        Ok(())
    }

    #[test]
    fn opening_unrecognized_bytes_never_discards_them() -> io::Result<()> {
        let dir = tempfile::tempdir()?;
        let path = dir.path().join("foreign.paper");
        let original = b"an unrelated single line without a newline";
        std::fs::write(&path, original)?;
        let opened = Sheet::open(&path);
        assert_eq!(std::fs::read(&path)?, original);
        assert!(opened.is_err());
        Ok(())
    }

    #[test]
    fn recover_torn_first_stroke_after_header() -> io::Result<()> {
        let dir = tempfile::tempdir()?;
        let path = dir.path().join("torn.paper");
        std::fs::write(&path, b"Digital Paper 1\t12\t{")?;
        let mut sheet = Sheet::open(&path)?;
        assert_eq!(sheet.paper().revision(), 0);
        sheet.commit(Event::new(
            0,
            Change::Draw {
                points: vec![Point(1, 2)],
            },
        ))?;
        drop(sheet);
        assert_eq!(Sheet::open(&path)?.paper().revision(), 1);
        Ok(())
    }

    #[test]
    fn corrupt_record_stops_recovery_instead_of_blank_sheet() -> io::Result<()> {
        let dir = tempfile::tempdir()?;
        let path = dir.path().join("damaged.paper");
        let damaged = b"Digital Paper 1\t12\t{}\n";
        std::fs::write(&path, damaged)?;
        assert!(Sheet::open(&path).is_err());
        assert_eq!(std::fs::read(&path)?, damaged);
        Ok(())
    }
}
