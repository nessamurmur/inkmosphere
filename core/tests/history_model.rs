use inkmosphere_core::paper::{Change, Event, Motion, Paper, Point, Rejection, StrokeId};
use quint_connect::{Config, Driver, Result, State, Step, runner};
use serde::Deserialize;
use std::{
    collections::{BTreeMap, BTreeSet},
    env,
    io::{self, Write},
    path::Path,
    process::Command,
};

const SHAPES: [&[Point]; 3] = [&[], &[Point(0, 0)], &[Point(0, 0), Point(1, 0)]];

// Seed 42 (100 traces x 12 steps) minimums: 90 requests/kind (Redo),
// 5 accepted/kind (Redo), and 87 replies/kind (Stale).
const MIN_REQUESTS_PER_KIND: usize = 10;
const MIN_ACCEPTED_PER_KIND: usize = 1;
const MIN_REPLIES_PER_KIND: usize = 10;

macro_rules! covered_enum {
    ($(#[$meta:meta])* enum $name:ident { $($variant:ident),+ $(,)? }) => {
        $(#[$meta])*
        enum $name {
            $($variant),+
        }

        impl $name {
            const ALL: &'static [Self] = &[$(Self::$variant),+];
        }
    };
}

covered_enum! {
    #[derive(Clone, Copy, Debug, Deserialize, PartialEq, Eq, PartialOrd, Ord)]
    enum RequestKind {
        Draw,
        Erase,
        Animate,
        AnimateArrowRight,
        Undo,
        UndoInk,
        Redo,
    }
}

impl RequestKind {
    fn from_change(change: &Change) -> Self {
        match change {
            Change::Draw { .. } => Self::Draw,
            Change::Erase { .. } => Self::Erase,
            Change::Animate { .. } => Self::Animate,
            Change::AnimateArrowRight { .. } => Self::AnimateArrowRight,
            Change::Undo { .. } => Self::Undo,
            Change::UndoInk { .. } => Self::UndoInk,
            Change::Redo { .. } => Self::Redo,
        }
    }
}

covered_enum! {
    #[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
    enum ReplyKind {
        Accepted,
        Retry,
        IdConflict,
        Stale,
        Invalid,
    }
}

fn rejection_reply(rejection: Rejection) -> (i64, ReplyKind) {
    match rejection {
        Rejection::IdConflict => (-1, ReplyKind::IdConflict),
        Rejection::Stale => (-2, ReplyKind::Stale),
        Rejection::Invalid => (-3, ReplyKind::Invalid),
    }
}

#[derive(Deserialize)]
struct Request {
    id: u32,
    base: u32,
    kind: RequestKind,
    arg: u32,
}

impl Request {
    fn event(self) -> Event {
        let edit = self.arg;
        let stroke_id = StrokeId(edit);
        let change = match self.kind {
            RequestKind::Draw => Change::Draw {
                points: SHAPES[self.arg as usize].to_vec(),
            },
            RequestKind::Erase => Change::Erase { stroke_id },
            RequestKind::Animate => Change::Animate { stroke_id },
            RequestKind::AnimateArrowRight => Change::AnimateArrowRight { stroke_id },
            RequestKind::Undo => Change::Undo { animation: edit },
            RequestKind::UndoInk => Change::UndoInk { edit },
            RequestKind::Redo => Change::Redo { edit },
        };
        Event {
            id: if self.id == 0 {
                String::new()
            } else {
                self.id.to_string()
            },
            base: self.base,
            change,
        }
    }
}

#[derive(Debug, Deserialize, PartialEq, Eq, PartialOrd, Ord)]
struct Stroke {
    id: u32,
    shape: usize,
}

#[derive(Debug, Deserialize, PartialEq)]
#[serde(rename_all = "camelCase")]
struct View {
    revision: u32,
    strokes: BTreeSet<Stroke>,
    animation: u32,
    target: u32,
    motion: String,
    undo: u32,
    undo_kind: String,
    redo: u32,
    reply: i64,
}

impl View {
    fn read(paper: &Paper, reply: i64) -> Self {
        let strokes = paper
            .strokes()
            .map(|(id, points)| Stroke {
                id: id.0,
                shape: SHAPES
                    .iter()
                    .position(|&p| p == points)
                    .expect("unexpected stroke points"),
            })
            .collect();
        let (animation, target, motion) = match paper.animation() {
            Some(a) => (
                a.revision,
                a.target.0,
                match a.motion {
                    Motion::Reveal => "Animate",
                    Motion::ArrowRight => "AnimateArrowRight",
                },
            ),
            None => (0, 0, ""),
        };
        let (undo, undo_kind) = match paper.undo() {
            Some(Change::Undo { animation }) => (animation, "Undo"),
            Some(Change::UndoInk { edit }) => (edit, "UndoInk"),
            None => (0, ""),
            other => panic!("unexpected undo {other:?}"),
        };
        let redo = match paper.redo() {
            Some(Change::Redo { edit }) => edit,
            None => 0,
            other => panic!("unexpected redo {other:?}"),
        };
        Self {
            revision: paper.revision(),
            strokes,
            animation,
            target,
            motion: motion.into(),
            undo,
            undo_kind: undo_kind.into(),
            redo,
            reply,
        }
    }
}

#[derive(Default)]
struct History {
    paper: Paper,
    events: Vec<Event>,
    reply: i64,
    traces: usize,
    requests: usize,
    actions: BTreeMap<String, usize>,
    request_counts: BTreeMap<RequestKind, usize>,
    accepted_counts: BTreeMap<RequestKind, usize>,
    reply_counts: BTreeMap<ReplyKind, usize>,
}

impl History {
    fn write_histogram(&self, out: &mut impl Write) -> io::Result<()> {
        writeln!(
            out,
            "Replayed {} traces with {} requests",
            self.traces, self.requests
        )?;
        write!(out, "  actions (mbt::actionTaken):")?;
        for (action, count) in &self.actions {
            write!(out, " {action}={count}")?;
        }
        writeln!(out)?;
        writeln!(out, "  request kinds (total/accepted):")?;
        for &kind in RequestKind::ALL {
            let total = self.request_counts.get(&kind).copied().unwrap_or(0);
            let accepted = self.accepted_counts.get(&kind).copied().unwrap_or(0);
            writeln!(out, "    {kind:?}: {total} ({accepted} accepted)")?;
        }
        writeln!(out, "  replies:")?;
        for &kind in ReplyKind::ALL {
            let count = self.reply_counts.get(&kind).copied().unwrap_or(0);
            writeln!(out, "    {kind:?}: {count}")?;
        }
        Ok(())
    }

    fn assert_coverage(&self, traces: usize, steps: usize) {
        let expected_requests = traces * steps;
        assert_eq!(self.traces, traces);
        assert_eq!(self.requests, expected_requests);
        assert_eq!(self.actions.get("init").copied().unwrap_or(0), traces);
        assert_eq!(
            self.actions.get("sample").copied().unwrap_or(0),
            expected_requests
        );
        assert_eq!(
            self.request_counts.values().sum::<usize>(),
            expected_requests
        );
        assert_eq!(self.reply_counts.values().sum::<usize>(), expected_requests);
        assert_eq!(
            self.accepted_counts.values().sum::<usize>(),
            self.reply_counts
                .get(&ReplyKind::Accepted)
                .copied()
                .unwrap_or(0)
        );
        for &kind in RequestKind::ALL {
            let count = self.request_counts.get(&kind).copied().unwrap_or(0);
            assert!(
                count >= MIN_REQUESTS_PER_KIND,
                "History replay under-covered request kind {kind:?}: observed {count}, required at least {MIN_REQUESTS_PER_KIND}"
            );
            let accepted = self.accepted_counts.get(&kind).copied().unwrap_or(0);
            assert!(
                accepted >= MIN_ACCEPTED_PER_KIND,
                "History replay under-covered accepted request kind {kind:?}: observed {accepted}, required at least {MIN_ACCEPTED_PER_KIND}"
            );
        }
        for &kind in ReplyKind::ALL {
            let count = self.reply_counts.get(&kind).copied().unwrap_or(0);
            assert!(
                count >= MIN_REPLIES_PER_KIND,
                "History replay under-covered reply kind {kind:?}: observed {count}, required at least {MIN_REPLIES_PER_KIND}"
            );
        }
    }
}

impl State<&mut History> for View {
    fn from_driver(driver: &&mut History) -> Result<Self> {
        let view = View::read(&driver.paper, driver.reply);
        let replay = Paper::replay(driver.events.clone()).expect("accepted log must replay");
        assert_eq!(View::read(&replay, driver.reply), view);
        Ok(view)
    }
}

impl Driver for &mut History {
    type State = View;

    fn config() -> Config {
        Config {
            state: &["view"],
            ..Config::default()
        }
    }

    fn step(&mut self, step: &Step) -> Result {
        *self.actions.entry(step.action_taken.clone()).or_default() += 1;
        match step.action_taken.as_str() {
            "init" => {
                self.paper = Paper::default();
                self.events.clear();
                self.reply = 0;
                self.traces += 1;
                return Ok(());
            }
            "sample" => {}
            other => panic!("unexpected action {other}"),
        }
        let pick = step.nondet_picks.get("request").expect("missing request");
        let event = Request::deserialize(pick.clone())?.event();
        let request_kind = RequestKind::from_change(&event.change);
        let before_revision = self.paper.revision();
        let (reply, reply_kind) = match self.paper.apply(event.clone()) {
            Ok(revision) if self.paper.revision() > before_revision => {
                (i64::from(revision), ReplyKind::Accepted)
            }
            Ok(revision) => (i64::from(revision), ReplyKind::Retry),
            Err(rejection) => rejection_reply(rejection),
        };
        self.requests += 1;
        *self.request_counts.entry(request_kind).or_default() += 1;
        if reply_kind == ReplyKind::Accepted {
            *self.accepted_counts.entry(request_kind).or_default() += 1;
            self.events.push(event);
        }
        *self.reply_counts.entry(reply_kind).or_default() += 1;
        self.reply = reply;
        Ok(())
    }
}

#[test]
fn paper_matches_history() -> Result {
    // quint-connect invokes "quint" on PATH. If only npm installed it, give the
    // test its own PATH without modifying the environment of a running process.
    let quint = if cfg!(windows) { "quint.cmd" } else { "quint" };
    let path = env::var_os("PATH").unwrap_or_default();
    if !env::split_paths(&path).any(|dir| dir.join(quint).is_file()) {
        let bin = Path::new("../quint/node_modules/.bin");
        if !bin.join(quint).is_file() {
            assert!(env::var_os("CI").is_none(), "Quint missing in CI");
            writeln!(
                io::stderr(),
                "Skipping history test. Install Quint with npm ci --prefix quint."
            )?;
            return Ok(());
        }
        let paths = std::iter::once(bin.canonicalize()?).chain(env::split_paths(&path));
        let status = Command::new(env::current_exe()?)
            .env("PATH", env::join_paths(paths)?)
            .arg("--nocapture")
            .status()?;
        assert!(status.success());
        return Ok(());
    }

    const TRACES: usize = 100;
    const STEPS: usize = 12;
    let mut driver = History::default();
    let config = runner::RunConfig {
        spec: "../quint/History.qnt".into(),
        main: None,
        init: None,
        step: Some("sample".into()),
        max_samples: Some(TRACES),
        max_steps: Some(STEPS),
        seed: "42".into(),
    };
    runner::run_test(
        &mut driver,
        runner::Config {
            test_name: "History".into(),
            gen_config: config,
        },
    )?;
    driver.write_histogram(&mut io::stderr())?;
    driver.assert_coverage(TRACES, STEPS);
    Ok(())
}
