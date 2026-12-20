use inkmosphere_core::paper::{Change, Event, Paper, Point, StrokeId};
use inkmosphere_mobile::Journal;
use quint_connect::{Config, Driver, Result, State, Step, quint_test, runner};
use serde::Deserialize;
use std::{
    collections::BTreeMap,
    env, fs,
    io::{self, Write},
    path::{Path, PathBuf},
    process::Command,
};
use tempfile::TempDir;

const HEADER: &[u8] = b"Digital Paper 1\t";
const HEADER_PREFIX: &[u8] = b"Digital Paper";
const HEADER_SUFFIX: &[u8] = b" 1\t";

#[derive(Debug, Clone, Copy, Deserialize, PartialEq, Eq)]
#[serde(tag = "tag")]
enum Reader {
    Rust,
    Sheet,
}

#[derive(Debug, Clone, Copy, Deserialize, PartialEq, Eq)]
#[serde(tag = "tag")]
enum Fault {
    Intact,
    BadHeader,
    BadChecksum,
    BadData,
    BadEvent,
    NoTab,
}

#[derive(Debug, Clone, Copy, Deserialize, PartialEq, Eq)]
#[serde(tag = "tag")]
enum Seen {
    Start,
    Opened,
    Busy,
    Refused,
    Appended,
    Torn,
    Closed,
    Damaged,
}

#[derive(Debug, Deserialize, PartialEq, Eq)]
struct WriterView {
    open: bool,
    failed: bool,
    events: Vec<u32>,
}

#[derive(Debug, Deserialize, PartialEq, Eq)]
struct StateView {
    file: Vec<String>,
    holder: u32,
    writers: BTreeMap<u32, WriterView>,
    paper: Vec<u32>,
}

#[derive(Debug, Deserialize, PartialEq, Eq)]
struct JournalView {
    seen: Seen,
    state: StateView,
}

fn make_event(index: u32, value: u32) -> Event {
    Event {
        id: format!("e-{index}-{value}"),
        base: index,
        change: Change::Draw {
            points: vec![Point(value as i32, index as i32)],
        },
    }
}

fn encode_event_json(index: u32, value: u32) -> Vec<u8> {
    serde_json::to_vec(&make_event(index, value)).expect("event serializes")
}

fn read_paper_events(paper: &Paper) -> Vec<u32> {
    (1..=paper.revision())
        .map(|rev| {
            let points = paper
                .stroke(StrokeId(rev))
                .expect("committed stroke must be visible");
            assert_eq!(points.len(), 1);
            points[0].0 as u32
        })
        .collect()
}

fn parse_file_symbols(raw: &[u8]) -> Vec<String> {
    if raw.is_empty() {
        return Vec::new();
    }
    let mut out = Vec::new();
    let mut rest = if let Some(rest) = raw.strip_prefix(HEADER) {
        out.push("Digital Paper".into());
        out.push(r" 1\t".into());
        rest
    } else if raw == HEADER_PREFIX {
        out.push("Digital Paper".into());
        return out;
    } else if let Some(rest) = raw.strip_prefix(b"? 1\t") {
        out.push("?".into());
        out.push(r" 1\t".into());
        rest
    } else if let Some(rest) = raw.strip_prefix(b"Digital Paper?") {
        out.push("Digital Paper".into());
        out.push("?".into());
        rest
    } else {
        panic!(
            "unexpected journal header: {:?}",
            String::from_utf8_lossy(raw)
        );
    };

    let mut frame_index = 0u32;
    let bad_crc = crc32fast::hash(b"{}").to_string();
    while !rest.is_empty() {
        let (chunk, has_nl) = match rest.iter().position(|&b| b == b'\n') {
            Some(pos) => {
                let chunk = &rest[..pos];
                rest = &rest[pos + 1..];
                (chunk, true)
            }
            None => {
                let chunk = rest;
                rest = &[];
                (chunk, false)
            }
        };
        let json1 = encode_event_json(frame_index, 1);
        let crc1 = crc32fast::hash(&json1).to_string();
        let json2 = encode_event_json(frame_index, 2);
        let crc2 = crc32fast::hash(&json2).to_string();
        assert_ne!(crc1, crc2);

        let rem = if let Some(rem) = chunk.strip_prefix(crc1.as_bytes()) {
            out.push("#1".into());
            rem
        } else if let Some(rem) = chunk.strip_prefix(crc2.as_bytes()) {
            out.push("#2".into());
            rem
        } else if let Some(rem) = chunk.strip_prefix(bad_crc.as_bytes()) {
            out.push("#?".into());
            rem
        } else {
            panic!(
                "unexpected checksum at frame {frame_index}: {:?}",
                String::from_utf8_lossy(chunk)
            );
        };

        if !rem.is_empty() {
            let rem = if let Some(rem) = rem.strip_prefix(b"\t") {
                out.push(r"\t".into());
                rem
            } else if let Some(rem) = rem.strip_prefix(b"?") {
                out.push("?".into());
                rem
            } else {
                panic!(
                    "unexpected separator at frame {frame_index}: {:?}",
                    String::from_utf8_lossy(rem)
                );
            };
            if !rem.is_empty() {
                if rem == json1.as_slice() {
                    out.push("{1}".into());
                } else if rem == json2.as_slice() {
                    out.push("{2}".into());
                } else if rem == b"{}" {
                    out.push("{}".into());
                } else {
                    panic!(
                        "unexpected payload at frame {frame_index}: {:?}",
                        String::from_utf8_lossy(rem)
                    );
                }
            }
        }
        if has_nl {
            out.push(r"\n".into());
            frame_index += 1;
        }
    }
    out
}

fn damage_file(path: &Path, fault: Fault, index: usize) {
    let raw = fs::read(path).expect("journal exists before damage");
    assert!(
        raw.starts_with(HEADER),
        "expected intact header before damage"
    );
    if fault == Fault::BadHeader {
        let mut damaged = Vec::new();
        match index {
            0 => {
                damaged.push(b'?');
                damaged.extend_from_slice(HEADER_SUFFIX);
                damaged.extend_from_slice(&raw[HEADER.len()..]);
            }
            1 => {
                damaged.extend_from_slice(HEADER_PREFIX);
                damaged.push(b'?');
                damaged.extend_from_slice(&raw[HEADER.len()..]);
            }
            other => panic!("unexpected header symbol index {other}"),
        }
        fs::write(path, damaged).expect("write damaged header");
        return;
    }

    let body = &raw[HEADER.len()..];
    let mut frames: Vec<&[u8]> = Vec::new();
    let mut pos = 0;
    while let Some(rel) = body[pos..].iter().position(|&b| b == b'\n') {
        frames.push(&body[pos..pos + rel]);
        pos += rel + 1;
    }
    let tail = &body[pos..];
    assert!(index < frames.len(), "frame index {index} out of bounds");

    let mut damaged = Vec::with_capacity(raw.len());
    damaged.extend_from_slice(HEADER);
    for (k, row) in frames.iter().enumerate() {
        if k != index {
            damaged.extend_from_slice(row);
            damaged.push(b'\n');
            continue;
        }
        let split = row
            .iter()
            .position(|&b| b == b'\t')
            .expect("intact frame tab");
        let crc_bytes = &row[..split];
        let json_bytes = &row[split + 1..];
        let json1 = encode_event_json(k as u32, 1);
        let json2 = encode_event_json(k as u32, 2);
        let orig = if json_bytes == json1.as_slice() {
            1u32
        } else if json_bytes == json2.as_slice() {
            2u32
        } else {
            panic!("unexpected intact frame json");
        };
        let other_json = encode_event_json(k as u32, 3 - orig);
        let other_crc = crc32fast::hash(&other_json).to_string();
        match fault {
            Fault::BadChecksum => {
                damaged.extend_from_slice(other_crc.as_bytes());
                damaged.push(b'\t');
                damaged.extend_from_slice(json_bytes);
                damaged.push(b'\n');
            }
            Fault::BadData => {
                damaged.extend_from_slice(crc_bytes);
                damaged.push(b'\t');
                damaged.extend_from_slice(&other_json);
                damaged.push(b'\n');
            }
            Fault::BadEvent => {
                let bad_crc = crc32fast::hash(b"{}").to_string();
                damaged.extend_from_slice(bad_crc.as_bytes());
                damaged.extend_from_slice(b"\t{}\n");
            }
            Fault::NoTab => {
                damaged.extend_from_slice(crc_bytes);
                damaged.push(b'?');
                damaged.extend_from_slice(json_bytes);
                damaged.push(b'\n');
            }
            Fault::Intact | Fault::BadHeader => unreachable!(),
        }
    }
    damaged.extend_from_slice(tail);
    fs::write(path, damaged).expect("write damaged frame");
}

struct JournalDriver {
    dir: Option<TempDir>,
    path: Option<PathBuf>,
    writers: BTreeMap<u32, Option<Journal>>,
    holder: u32,
    paper: Vec<u32>,
    seen: Seen,
    allow_sheet_shared: bool,
    traces: usize,
    steps: usize,
}

impl JournalDriver {
    fn rust_only() -> Self {
        Self::new(false)
    }

    fn shared_reader() -> Self {
        Self::new(true)
    }

    fn new(allow_sheet_shared: bool) -> Self {
        let mut writers = BTreeMap::new();
        writers.insert(1, None);
        writers.insert(2, None);
        Self {
            dir: None,
            path: None,
            writers,
            holder: 0,
            paper: Vec::new(),
            seen: Seen::Start,
            allow_sheet_shared,
            traces: 0,
            steps: 0,
        }
    }

    fn path(&self) -> &Path {
        self.path.as_deref().expect("trace initialized")
    }

    fn reset(&mut self) {
        for writer in self.writers.values_mut() {
            *writer = None;
        }
        let dir = TempDir::new().expect("tempdir");
        self.path = Some(dir.path().join("sheet.paper"));
        self.dir = Some(dir);
        self.holder = 0;
        self.paper.clear();
        self.seen = Seen::Start;
        self.traces += 1;
    }

    fn open_file(&mut self, p: u32, reader: Reader) {
        if reader == Reader::Sheet && !self.allow_sheet_shared {
            panic!("Reader::Sheet is not driven by rust_only JournalDriver");
        }
        let path = self.path().to_path_buf();
        match Journal::open(&path) {
            Ok(journal) => {
                self.paper = read_paper_events(journal.paper());
                self.holder = p;
                self.writers.insert(p, Some(journal));
                self.seen = Seen::Opened;
            }
            Err(err) => {
                let busy = err
                    .get_ref()
                    .and_then(|e| e.downcast_ref::<fs::TryLockError>())
                    .is_some();
                self.seen = if busy { Seen::Busy } else { Seen::Refused };
            }
        }
    }

    fn commit(&mut self, p: u32, e: u32) {
        let journal = self
            .writers
            .get_mut(&p)
            .and_then(Option::as_mut)
            .expect("writer must be open");
        let index = journal.paper().revision();
        journal
            .commit(make_event(index, e))
            .expect("valid commit must succeed");
        self.seen = Seen::Appended;
    }

    fn tear(&mut self, p: u32, e: u32, kept: usize) {
        let path = self.path().to_path_buf();
        let file_len = fs::metadata(&path).map(|m| m.len()).unwrap_or(0);
        let journal = self
            .writers
            .get_mut(&p)
            .and_then(Option::as_mut)
            .expect("writer must be open");
        let index = journal.paper().revision();
        let event = make_event(index, e);
        let json = serde_json::to_vec(&event).expect("event json");
        let crc = crc32fast::hash(&json).to_string();

        let mut sym_lens = Vec::with_capacity(6);
        if file_len == 0 {
            sym_lens.push(HEADER_PREFIX.len());
            sym_lens.push(HEADER_SUFFIX.len());
        }
        sym_lens.push(crc.len());
        sym_lens.push(1);
        sym_lens.push(json.len());
        sym_lens.push(1);
        let keep_bytes: usize = sym_lens.into_iter().take(kept).sum();

        journal
            .commit_torn(event, keep_bytes)
            .expect("torn commit seam");
        assert!(journal.failed(), "failed flag must stay set after tear");
        assert!(
            journal.commit(make_event(index, e)).is_err(),
            "failed writer must refuse further commits"
        );
        self.seen = Seen::Torn;
    }

    fn close(&mut self, p: u32) {
        let slot = self.writers.get_mut(&p).expect("known proc");
        assert!(slot.is_some(), "cannot close unopened writer");
        *slot = None;
        if self.holder == p {
            self.holder = 0;
        }
        self.seen = Seen::Closed;
    }

    fn corrupt(&mut self, fault: Fault, index: usize) {
        let path = self.path().to_path_buf();
        damage_file(&path, fault, index);
        self.seen = Seen::Damaged;
    }
}

impl State<JournalDriver> for JournalView {
    fn from_driver(driver: &JournalDriver) -> Result<Self> {
        let raw = if driver.path().exists() {
            fs::read(driver.path())?
        } else {
            Vec::new()
        };
        let file = parse_file_symbols(&raw);
        let writers = driver
            .writers
            .iter()
            .map(|(&p, slot)| {
                let view = match slot {
                    Some(journal) => WriterView {
                        open: true,
                        failed: journal.failed(),
                        events: read_paper_events(journal.paper()),
                    },
                    None => WriterView {
                        open: false,
                        failed: false,
                        events: Vec::new(),
                    },
                };
                (p, view)
            })
            .collect();
        Ok(JournalView {
            seen: driver.seen,
            state: StateView {
                file,
                holder: driver.holder,
                writers,
                paper: driver.paper.clone(),
            },
        })
    }
}

impl State<&mut JournalDriver> for JournalView {
    fn from_driver(driver: &&mut JournalDriver) -> Result<Self> {
        <Self as State<JournalDriver>>::from_driver(driver)
    }
}

impl Driver for JournalDriver {
    type State = JournalView;

    fn config() -> Config {
        Config {
            state: &[],
            nondet: &["traceOp"],
        }
    }

    fn step(&mut self, step: &Step) -> Result {
        match step.action_taken.as_str() {
            "Init" => self.reset(),
            "OpenFile" => {
                let p = u32::deserialize(step.nondet_picks.get("p").expect("missing p").clone())?;
                let reader = Reader::deserialize(
                    step.nondet_picks
                        .get("reader")
                        .expect("missing reader")
                        .clone(),
                )?;
                self.steps += 1;
                self.open_file(p, reader);
            }
            "Commit" => {
                let p = u32::deserialize(step.nondet_picks.get("p").expect("missing p").clone())?;
                let e = u32::deserialize(step.nondet_picks.get("e").expect("missing e").clone())?;
                self.steps += 1;
                self.commit(p, e);
            }
            "Tear" => {
                let p = u32::deserialize(step.nondet_picks.get("p").expect("missing p").clone())?;
                let e = u32::deserialize(step.nondet_picks.get("e").expect("missing e").clone())?;
                let kept = usize::deserialize(
                    step.nondet_picks.get("kept").expect("missing kept").clone(),
                )?;
                self.steps += 1;
                self.tear(p, e, kept);
            }
            "Close" => {
                let p = u32::deserialize(step.nondet_picks.get("p").expect("missing p").clone())?;
                self.steps += 1;
                self.close(p);
            }
            "Corrupt" => {
                let f = Fault::deserialize(step.nondet_picks.get("f").expect("missing f").clone())?;
                let i = usize::deserialize(step.nondet_picks.get("i").expect("missing i").clone())?;
                self.steps += 1;
                self.corrupt(f, i);
            }
            other => panic!("unexpected journal action {other}"),
        }
        Ok(())
    }
}

impl Driver for &mut JournalDriver {
    type State = JournalView;

    fn config() -> Config {
        JournalDriver::config()
    }

    fn step(&mut self, step: &Step) -> Result {
        (*self).step(step)
    }
}

fn ensure_quint(test_name: &str) -> bool {
    let quint = if cfg!(windows) { "quint.cmd" } else { "quint" };
    let path = env::var_os("PATH").unwrap_or_default();
    if env::split_paths(&path).any(|dir| dir.join(quint).is_file()) {
        return true;
    }
    let bin = Path::new("../quint/node_modules/.bin");
    if !bin.join(quint).is_file() {
        assert!(env::var_os("CI").is_none(), "Quint missing in CI");
        let _ = writeln!(
            io::stderr(),
            "Skipping {test_name}. Install Quint with npm ci --prefix quint."
        );
        return false;
    }
    let paths =
        std::iter::once(bin.canonicalize().expect("quint bin path")).chain(env::split_paths(&path));
    let status = Command::new(env::current_exe().expect("test binary"))
        .env("PATH", env::join_paths(paths).expect("PATH"))
        .args(["--exact", test_name, "--nocapture"])
        .status()
        .expect("re-exec journal model test");
    assert!(status.success(), "{test_name} failed");
    false
}

#[test]
fn journal_matches_model() -> Result {
    if !ensure_quint("journal_matches_model") {
        return Ok(());
    }
    const TRACES: usize = 200;
    const STEPS: usize = 20;
    let mut driver = JournalDriver::rust_only();
    let config = runner::RunConfig {
        spec: "../quint/Journal_test.qnt".into(),
        main: Some("Journal_test".into()),
        init: None,
        step: Some("stepRust".into()),
        max_samples: Some(TRACES),
        max_steps: Some(STEPS),
        seed: "42".into(),
    };
    runner::run_test(
        &mut driver,
        runner::Config {
            test_name: "Journal".into(),
            gen_config: config,
        },
    )?;
    assert_eq!(driver.traces, TRACES);
    assert_eq!(driver.steps, TRACES * STEPS);
    writeln!(
        io::stderr(),
        "Replayed {} journal traces x {} steps ({} operations)",
        driver.traces,
        STEPS,
        driver.steps
    )?;
    Ok(())
}

macro_rules! replay_journal_rust {
    ($fn_name:ident, $quint_name:literal) => {
        #[quint_test(spec = "../quint/Journal_test.qnt", test = $quint_name, max_samples = 1, seed = "42")]
        fn $fn_name() -> impl Driver {
            if !ensure_quint(stringify!($fn_name)) {
                return;
            }
            JournalDriver::rust_only()
        }
    };
}

macro_rules! replay_journal_shared {
    ($fn_name:ident, $quint_name:literal) => {
        #[quint_test(spec = "../quint/Journal_test.qnt", test = $quint_name, max_samples = 1, seed = "42")]
        fn $fn_name() -> impl Driver {
            if !ensure_quint(stringify!($fn_name)) {
                return;
            }
            JournalDriver::shared_reader()
        }
    };
}

// Pure Rust-reader runs from Journal_test.qnt (5 of 12).
replay_journal_rust!(replay_first_append, "firstAppendTest");
replay_journal_rust!(replay_torn_first_frame, "tornFirstFrameTest");
replay_journal_rust!(replay_bad_checksum, "badChecksumTest");
replay_journal_rust!(replay_bad_header, "badHeaderTest");
replay_journal_rust!(replay_bad_event_rust, "badEventRustTest");

// Shared format and lock runs whose Sheet opens have identical model semantics to Rust (6 of 12).
// Not replayed: badEventSheetTest (1 of 12), which tests Gleam sheet/src/journal.erl truncating
// an unfinished tail before JSON decode; Rust Journal::open refuses before truncating.
replay_journal_shared!(replay_torn_header, "tornHeaderTest");
replay_journal_shared!(replay_torn_tail, "tornTailTest");
replay_journal_shared!(replay_sync_failed, "syncFailedTest");
replay_journal_shared!(replay_bad_data, "badDataTest");
replay_journal_shared!(replay_missing_tab, "missingTabTest");
replay_journal_shared!(replay_lock, "lockTest");
