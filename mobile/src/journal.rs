//! The same checksummed event stream as sheet/src/journal.erl.
use inkmosphere_core::paper::{Event, Paper};
use std::{
    fs::{File, OpenOptions},
    io::{self, BufRead, BufReader, Read, Write},
    path::Path,
};

const HEADER: &[u8] = b"Digital Paper 1\t";
const MAX_FRAME: u64 = 1 << 20;

pub struct Journal {
    file: File,
    paper: Paper,
    failed: bool,
}

fn damaged() -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, "Damaged sheet record")
}

impl Journal {
    pub fn open(path: &Path) -> io::Result<Self> {
        let file = OpenOptions::new()
            .create(true)
            .read(true)
            .append(true)
            .open(path)?;
        file.try_lock().map_err(io::Error::other)?;
        let mut paper = Paper::default();
        if file.metadata()?.len() > 0 {
            let mut reader = BufReader::new(&file);
            let mut header = [0; HEADER.len()];
            reader.read_exact(&mut header)?;
            if header != HEADER {
                return Err(damaged());
            }
            let mut valid = HEADER.len() as u64;
            let mut row = Vec::new();
            loop {
                row.clear();
                let size = reader
                    .by_ref()
                    .take(MAX_FRAME)
                    .read_until(b'\n', &mut row)? as u64;
                if size == 0 {
                    break;
                }
                if size == MAX_FRAME {
                    return Err(damaged());
                }
                if row.pop() != Some(b'\n') {
                    // A crash can leave one unfinished append after the last complete record.
                    file.set_len(valid)?;
                    file.sync_all()?;
                    break;
                }
                let split = row.iter().position(|b| *b == b'\t').ok_or_else(damaged)?;
                let data = &row[split + 1..];
                if crc32fast::hash(data).to_string().as_bytes() != &row[..split] {
                    return Err(damaged());
                }
                let event: Event = serde_json::from_slice(data)?;
                if event.base != paper.revision() {
                    return Err(damaged());
                }
                paper.apply(event).map_err(|_| damaged())?;
                valid += size;
            }
        }
        Ok(Self {
            file,
            paper,
            failed: false,
        })
    }

    pub fn paper(&self) -> &Paper {
        &self.paper
    }

    pub fn commit(&mut self, event: Event) -> io::Result<u32> {
        if self.failed {
            return Err(io::Error::other("Reopen the sheet before writing again"));
        }
        let mut next = self.paper.clone();
        let revision = next
            .apply(event.clone())
            .map_err(|_| io::Error::other("Invalid edit"))?;
        if revision <= self.paper.revision() {
            return Ok(revision);
        }
        let json = serde_json::to_vec(&event)?;
        let mut bytes = Vec::new();
        if self.file.metadata()?.len() == 0 {
            bytes.extend_from_slice(HEADER);
        }
        write!(bytes, "{}\t", crc32fast::hash(&json))?;
        bytes.extend(json);
        bytes.push(b'\n');
        // A failed sync leaves an uncertain tail. Only a new reader can decide
        // whether retrying the operation needs an append.
        self.failed = true;
        self.file.write_all(&bytes)?;
        self.file.sync_all()?;
        self.failed = false;
        self.paper = next;
        Ok(revision)
    }
}
