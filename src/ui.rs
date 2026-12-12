mod canvas;
mod sharing;

use crate::{
    agent::{Mode, Pending},
    document::Region,
    mcp::{Action, Proposal},
    paper::{Change, Event, Point, StrokeId},
    selection::{Draft, Gesture, interpret},
    share::Share,
    sheet::Sheet,
};
use iced::{
    Color, Element, Fill, Point as Position, Size, Subscription, Vector, color,
    time::{self, Duration, Instant},
    widget::Canvas,
    window,
};
use std::{io, path::Path};

pub const SIZE: Size = Size::new(1024.0, 720.0);
const GRAPHITE: Color = color!(0x202d3b);
const TEAL: Color = color!(0x0d756c);
const NOTE: Color = color!(0x215184);
const PAPER: Color = color!(0xfdfcf8);

pub struct App {
    sheet: Sheet,
    mode: Mode,
    clipboard: Option<arboard::Clipboard>,
    camera: canvas::Camera,
    region: Option<Region>,
    phase: Phase,
    size: Size,
    started: Instant,
    now: Instant,
}

enum Phase {
    Drawing,
    Selecting,
    Lasso,
    Published(Share),
    Writing(Draft),
    Waiting(Draft, Pending),
    Preview(Draft, Proposal),
}

#[derive(Debug, Clone)]
pub enum Message {
    Stroke(Vec<Point>),
    Pan(Vector),
    Zoom(Position, f32),
    ResetView,
    Fit,
    SelectRegion,
    SelectLine,
    Send,
    CopyImage,
    Cancel,
    Keep,
    Undo,
    Tick(Instant),
    Resize(Size),
}

impl App {
    pub fn open(path: &Path, mode: Mode) -> io::Result<Self> {
        let sheet = Sheet::open(path)?;
        let mut camera = canvas::Camera::default();
        if let Some((min, max)) = sheet.paper().bounds()
            && (max.0 < 0 || max.1 < 0 || min.0 as f32 > SIZE.width || min.1 as f32 > SIZE.height)
        {
            camera.fit(sheet.paper(), SIZE);
        }
        let now = Instant::now();
        Ok(Self {
            sheet,
            mode,
            clipboard: None,
            camera,
            region: None,
            phase: Phase::Drawing,
            size: SIZE,
            started: now,
            now,
        })
    }

    pub fn update(&mut self, message: Message) {
        match message {
            Message::Stroke(points) => self.stroke(points),
            Message::Pan(delta) => self.camera.offset += delta,
            Message::Zoom(at, factor) => self.camera.zoom(at, factor),
            Message::ResetView => self.camera = canvas::Camera::default(),
            Message::Fit => self.camera.fit(self.sheet.paper(), self.size),
            Message::SelectRegion | Message::SelectLine => {
                if self.draft().is_none() {
                    self.region = None;
                    self.phase = if matches!(message, Message::SelectRegion) {
                        eprintln!(
                            "Drag between opposite corners to select an area. Esc clears it."
                        );
                        Phase::Selecting
                    } else {
                        eprintln!("Circle one whole line. Esc returns to drawing.");
                        Phase::Lasso
                    };
                }
            }
            Message::Cancel => {
                if let Phase::Waiting(draft, _) = &self.phase {
                    self.phase = Phase::Writing(draft.clone());
                    eprintln!("Request stopped. Ctrl+Enter retries. Esc discards the note.");
                } else {
                    self.region = None;
                    self.phase = Phase::Drawing;
                    eprintln!("Back to drawing. No active share.");
                }
            }
            Message::Send => match &self.phase {
                Phase::Drawing | Phase::Published(_) => self.share_document(false),
                Phase::Writing(_) => self.send(),
                Phase::Waiting(_, pending) => {
                    if let Some(share) = pending.share() {
                        sharing::recopy(&mut self.clipboard, share);
                    }
                }
                Phase::Selecting | Phase::Lasso => eprintln!("Select the ink first. Esc cancels."),
                Phase::Preview(..) => {}
            },
            Message::CopyImage => {
                if matches!(self.phase, Phase::Drawing | Phase::Published(_)) {
                    self.share_document(true);
                }
            }
            Message::Keep => {
                if let Phase::Preview(draft, proposal) = &self.phase {
                    if proposal
                        .check(self.sheet.paper().revision(), draft.target)
                        .is_err()
                    {
                        self.phase = Phase::Drawing;
                        eprintln!("The page changed. Circle the line again.");
                        return;
                    }
                    self.commit(Event::new(
                        proposal.revision,
                        Change::Animate {
                            stroke_id: proposal.stroke_id,
                        },
                    ));
                    self.restart_playback();
                }
            }
            Message::Undo => {
                if let Phase::Writing(draft) = &mut self.phase {
                    if draft.note.pop().is_none() {
                        self.phase = Phase::Drawing;
                    }
                } else if !matches!(self.phase, Phase::Drawing) || self.region.is_some() {
                    self.update(Message::Cancel);
                } else if let Some(animation) = self.sheet.paper().animation() {
                    self.commit(Event::new(
                        self.sheet.paper().revision(),
                        Change::Undo {
                            animation: animation.revision,
                        },
                    ));
                }
            }
            Message::Tick(now) => {
                self.now = now;
                self.poll();
            }
            Message::Resize(size) => self.size = size,
        }
    }

    fn restart_playback(&mut self) {
        self.started = Instant::now();
        self.now = self.started;
    }

    fn commit(&mut self, event: Event) {
        self.phase = Phase::Drawing;
        if let Err(error) = self.sheet.commit(event) {
            eprintln!("Could not save this change. {error}");
        }
    }

    fn stroke(&mut self, points: Vec<Point>) {
        match &mut self.phase {
            Phase::Selecting => {
                if let Some(region) = points
                    .first()
                    .zip(points.last())
                    .and_then(|(&a, &b)| Region::new(a, b))
                {
                    self.region = Some(region);
                    self.phase = Phase::Drawing;
                    eprintln!("Only the selected area will be shared. Esc clears it.");
                } else {
                    eprintln!("Drag a larger area. Esc cancels.");
                }
            }
            Phase::Lasso => match interpret(self.sheet.paper(), &points) {
                Gesture::Selected(draft) if self.sheet.paper().animation().is_none() => {
                    self.phase = Phase::Writing(draft);
                    eprintln!("Write a note. Ctrl+Enter sends it. Esc cancels.");
                }
                Gesture::Selected(_) => eprintln!("Undo the existing animation first."),
                Gesture::Unclear(hint) => eprintln!("{hint}"),
                Gesture::Ink => eprintln!("Circle one whole line. Esc cancels."),
            },
            Phase::Writing(draft) => draft.note.push(points),
            // A normal stroke, even a closed loop, is always ink. New ink revokes a share.
            _ => self.commit(Event::new(
                self.sheet.paper().revision(),
                Change::Draw { points },
            )),
        }
    }

    fn send(&mut self) {
        let Phase::Writing(draft) = &self.phase else {
            return;
        };
        match draft
            .capture(self.sheet.paper())
            .and_then(|s| Pending::send(&self.mode, s))
        {
            Ok(pending) => {
                if let Some(share) = pending.share()
                    && !sharing::recopy(&mut self.clipboard, share)
                {
                    return;
                }
                self.phase = Phase::Waiting(draft.clone(), pending);
            }
            Err(error) => eprintln!("Cannot send selection. {error} Ctrl+Enter retries."),
        }
    }

    fn poll(&mut self) {
        if matches!(&self.phase, Phase::Published(share) if share.expired()) {
            self.phase = Phase::Drawing;
            eprintln!("Share expired. Ctrl+Enter creates a new share.");
        }
        let Phase::Waiting(draft, pending) = &mut self.phase else {
            return;
        };
        match pending.poll() {
            Ok(None) => return,
            Ok(Some(proposal)) => {
                match proposal.action {
                    Action::AnimateLeftToRight => {
                        self.phase = Phase::Preview(draft.clone(), proposal);
                        self.restart_playback();
                        eprintln!("Preview only. Ctrl+K keeps it. Esc discards it.");
                        return;
                    }
                    Action::Unclear => eprintln!("What should this line do? Write it again."),
                    Action::Unsupported => eprintln!(
                        "This preview supports left-to-right animation. Rewrite the note or press Esc."
                    ),
                }
                draft.note.clear();
            }
            Err(error) => eprintln!("{error} The note is intact. Ctrl+Enter retries."),
        }
        self.phase = Phase::Writing(draft.clone());
    }

    pub fn waiting(&self) -> bool {
        matches!(self.phase, Phase::Waiting(..))
    }
    pub fn previewing(&self) -> bool {
        matches!(self.phase, Phase::Preview(..))
    }

    fn draft(&self) -> Option<&Draft> {
        match &self.phase {
            Phase::Writing(d) | Phase::Waiting(d, _) | Phase::Preview(d, _) => Some(d),
            _ => None,
        }
    }

    fn animated(&self) -> Option<StrokeId> {
        if let Phase::Preview(_, p) = &self.phase {
            Some(p.stroke_id)
        } else {
            self.sheet.paper().animation().map(|a| a.target)
        }
    }

    fn elapsed(&self) -> f32 {
        self.now
            .saturating_duration_since(self.started)
            .as_secs_f32()
    }

    pub fn subscription(&self) -> Subscription<Message> {
        let resize = window::resize_events().map(|(_, size)| Message::Resize(size));
        let interval = if self.animated().is_some() {
            16
        } else if self.waiting() {
            100
        } else if matches!(self.phase, Phase::Published(_)) {
            500
        } else {
            return resize;
        };
        Subscription::batch([
            resize,
            time::every(Duration::from_millis(interval)).map(Message::Tick),
        ])
    }

    pub fn view(&self) -> Element<'_, Message> {
        Canvas::new(self).width(Fill).height(Fill).into()
    }
}
