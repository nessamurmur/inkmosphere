mod canvas;
mod desktop;
mod overlay;
pub mod tablet;
use desktop::{Desktop, Panel};
pub use desktop::{Destination, Input, Trigger};
pub use tablet::{TabletEvent, ToolKind};
mod sharing;

use inkmosphere_core::interaction::Camera;
pub use inkmosphere_core::interaction::Intent as Message;

use crate::{
    agent::{Mode, Pending},
    document::Region,
    mcp::{Action, Proposal},
    paper::{Change, Event, Motion, Point, StrokeId},
    selection::{Draft, Gesture, interpret},
    share::Share,
    sheet::Sheet,
};
use iced::{
    Color, Element, Fill, Size, Subscription, color,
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
    desktop: Desktop,
    tablet: tablet::TabletState,
    clipboard: Option<arboard::Clipboard>,
    camera: Camera,
    region: Option<Region>,
    phase: Phase,
    size: [f32; 2],
    started: Instant,
    now: Instant,
}

enum Phase {
    Drawing,
    Selecting,
    Lasso,
    Published(Share),
    SendingVoice,
    InkPreview(Vec<Point>),
    Writing {
        draft: Draft,
        needs_correction: bool,
    },
    Waiting(Draft, Pending),
    Preview(Draft, Proposal),
}

impl App {
    pub fn open(path: &Path, mode: Mode) -> io::Result<Self> {
        let sheet = Sheet::open(path)?;
        let mut camera = Camera::default();
        let viewport = Region {
            min: Point(0, 0),
            max: Point(SIZE.width as i32, SIZE.height as i32),
        };
        if !sheet
            .paper()
            .strokes()
            .any(|(_, ink)| viewport.intersects(ink))
        {
            camera.fit(sheet.paper(), [SIZE.width, SIZE.height]);
        }
        let now = Instant::now();
        Ok(Self {
            sheet,
            mode,
            desktop: Desktop::default(),
            tablet: tablet::TabletState::default(),
            clipboard: None,
            camera,
            region: None,
            phase: Phase::Drawing,
            size: [SIZE.width, SIZE.height],
            started: now,
            now,
        })
    }

    pub fn update(&mut self, message: Message) {
        match message {
            Message::Stroke(points) => self.stroke(points),
            Message::Erase(at) => {
                if matches!(self.phase, Phase::Drawing | Phase::Published(_)) {
                    self.correct(self.camera.erase(self.sheet.paper(), at));
                }
            }
            Message::Pan(delta) => self.camera.pan(delta),
            Message::Zoom(at, factor) => self.camera.zoom(at, factor),
            Message::Pinch { from, to, factor } => self.camera.pinch(from, to, factor),
            Message::ResetView => self.camera = Camera::default(),
            Message::Fit => self.camera.fit(self.sheet.paper(), self.size),
            Message::SelectRegion | Message::SelectLine => {
                if self.draft().is_none() {
                    self.desktop.words.clear();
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
            // Aborting one pointer action must never widen the next share.
            // Esc still withdraws a live request, even in the middle of a drag.
            Message::CancelContact => self.withdraw_request(),
            Message::Cancel if self.waiting() || matches!(self.phase, Phase::Published(_)) => {
                self.withdraw_request()
            }
            Message::Cancel if matches!(self.phase, Phase::InkPreview(_)) => {
                self.phase = Phase::Drawing;
            }
            Message::Cancel => {
                self.region = None;
                self.phase = Phase::Drawing;
                eprintln!("Back to drawing. No active share.");
            }
            Message::Send if self.sending() => {
                self.notice("Waiting for the chat to confirm delivery.")
            }
            Message::Send => match &self.phase {
                Phase::Drawing | Phase::Published(_) => self.share_document(),
                Phase::Writing {
                    needs_correction: true,
                    ..
                } => self.notice("Correct the note first. Ctrl+Z removes a stroke."),
                Phase::Writing { .. } => self.send(),
                Phase::Waiting(_, pending) if pending.share().is_some() => self.send(),
                Phase::Selecting | Phase::Lasso => self.notice("Select ink first. Esc cancels."),
                Phase::Waiting(..)
                | Phase::Preview(..)
                | Phase::InkPreview(_)
                | Phase::SendingVoice => {}
            },
            Message::CopyImage => {
                if let Err(e) = self.copy_image() {
                    self.notice(format!("Could not copy an image. {e}"));
                }
            }
            Message::Keep => {
                if let Phase::InkPreview(points) = &self.phase {
                    self.commit(Event::new(
                        self.sheet.paper().revision(),
                        Change::Draw {
                            points: points.clone(),
                        },
                    ));
                } else if let Phase::Preview(draft, proposal) = &self.phase {
                    if proposal
                        .check(self.sheet.paper().revision(), draft.target)
                        .is_err()
                    {
                        self.phase = Phase::Drawing;
                        self.notice("The page changed. Circle the line again.");
                        return;
                    }
                    if let Some(motion) = proposal.action.motion() {
                        self.commit(Event::new(
                            proposal.revision,
                            motion.change(proposal.stroke_id),
                        ));
                        self.restart_playback();
                    }
                }
            }
            Message::Undo => {
                if let Phase::Writing {
                    draft,
                    needs_correction,
                } = &mut self.phase
                {
                    *needs_correction = false;
                    if draft.note.pop().is_none() {
                        self.phase = Phase::Drawing;
                    }
                } else if matches!(self.phase, Phase::Drawing | Phase::Published(_)) {
                    self.correct(self.sheet.paper().undo());
                } else {
                    self.update(Message::Cancel);
                }
            }
            Message::Redo => {
                if matches!(self.phase, Phase::Drawing | Phase::Published(_)) {
                    self.correct(self.sheet.paper().redo());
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

    fn correct(&mut self, change: Option<Change>) {
        if let Some(change) = change {
            let before = self.sheet.paper().animation();
            self.commit(Event::new(self.sheet.paper().revision(), change));
            if self.sheet.paper().animation() != before {
                self.restart_playback();
            }
        }
    }

    fn commit(&mut self, event: Event) {
        self.phase = Phase::Drawing;
        if let Err(error) = self.sheet.commit(event) {
            self.notice(format!("Could not save this change. {error}"));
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
                    self.notice("Draw a larger box. Esc cancels.");
                }
            }
            Phase::Lasso => match interpret(self.sheet.paper(), &points) {
                Gesture::Selected(draft) if self.sheet.paper().animation().is_none() => {
                    self.phase = Phase::Writing {
                        draft,
                        needs_correction: false,
                    };
                    let action = match self.mode {
                        Mode::Chat => "copies a request for your chat",
                        Mode::Codex(_) => "starts standalone Codex",
                        Mode::Handoff(_) => "prepares the separate client handoff",
                    };
                    eprintln!("Write a note. Ctrl+Enter {action}. Esc cancels.");
                }
                Gesture::Selected(_) => self.notice("Undo the existing animation first."),
                Gesture::Unclear(hint) => self.notice(hint),
                Gesture::Ink => self.notice("Circle one whole line. Esc cancels."),
            },
            Phase::Writing {
                draft,
                needs_correction,
            } => {
                draft.note.push(points);
                *needs_correction = false;
            }
            // A normal stroke, even a closed loop, is always ink. New ink revokes a share.
            _ => self.commit(Event::new(
                self.sheet.paper().revision(),
                Change::Draw { points },
            )),
        }
    }

    fn poll(&mut self) {
        if let Phase::Published(share) = &self.phase {
            if share.expired() {
                self.phase = Phase::Drawing;
                self.notice("Request expired. Ctrl+Enter retries with the same selection.");
            } else if let Some(response) = share.response().transpose() {
                self.review_drawing(response);
            }
        }
        let Phase::Waiting(draft, pending) = &mut self.phase else {
            return;
        };
        let (needs_correction, feedback) = match pending.poll() {
            Ok(None) => return,
            Ok(Some(proposal)) => {
                let hint = match proposal.action {
                    Action::AnimateLeftToRight | Action::AnimateArrowRight => {
                        self.phase = Phase::Preview(draft.clone(), proposal);
                        self.restart_playback();
                        eprintln!("Preview only. Ctrl+K keeps it. Esc discards it.");
                        return;
                    }
                    Action::Unclear => {
                        "What should this line do? Add details or press Ctrl+Z to revise."
                    }
                    Action::Unsupported => {
                        "Try a rightward arrow or a left-to-right reveal. Rewrite the note or press Esc."
                    }
                };
                (true, hint.to_owned())
            }
            Err(error) => (
                false,
                format!("{error} Your note is intact. Ctrl+Enter retries."),
            ),
        };
        self.phase = Phase::Writing {
            draft: draft.clone(),
            needs_correction,
        };
        self.notice(feedback);
    }

    pub fn waiting(&self) -> bool {
        matches!(self.phase, Phase::Waiting(..))
    }
    pub fn previewing(&self) -> bool {
        matches!(self.phase, Phase::Preview(..) | Phase::InkPreview(_))
    }

    fn draft(&self) -> Option<&Draft> {
        match &self.phase {
            Phase::Writing { draft: d, .. } | Phase::Waiting(d, _) | Phase::Preview(d, _) => {
                Some(d)
            }
            _ => None,
        }
    }

    fn animated(&self) -> Option<(StrokeId, Motion)> {
        if let Phase::Preview(_, p) = &self.phase {
            Some((p.stroke_id, p.action.motion()?))
        } else {
            self.sheet.paper().animation().map(|a| (a.target, a.motion))
        }
    }

    fn elapsed(&self) -> f32 {
        self.now
            .saturating_duration_since(self.started)
            .as_secs_f32()
    }

    pub fn subscription(&self) -> Subscription<Input> {
        let mut subs = vec![
            window::resize_events()
                .map(|(_, size)| Input::Paper(Message::Resize([size.width, size.height]))),
            window::open_events().map(Input::WindowOpened),
            window::close_events().map(Input::WindowClosed),
            iced::event::listen_with(|event, _, _| match event {
                iced::Event::Keyboard(iced::keyboard::Event::ModifiersChanged(mods)) => {
                    Some(Input::ShiftHeld(mods.shift()))
                }
                iced::Event::Window(window::Event::Unfocused) => Some(Input::WindowUnfocused),
                _ => None,
            }),
        ];
        #[cfg(target_os = "linux")]
        if let Some(handle) = self.desktop.wayland {
            subs.push(tablet::wayland::subscription(handle).map(Input::Tablet));
        }
        if matches!(self.desktop.panel, Panel::Papers { .. }) {
            // A focused text input captures Escape to blur itself.
            subs.push(iced::event::listen_with(|event, _, _| {
                use iced::{
                    Event,
                    keyboard::{self, Key, key::Named},
                };
                matches!(
                    event,
                    Event::Keyboard(keyboard::Event::KeyPressed {
                        key: Key::Named(Named::Escape),
                        repeat: false,
                        ..
                    })
                )
                .then_some(Input::Paper(Message::Cancel))
            }));
        }
        let interval = if self.animated().is_some() {
            Some(16)
        } else if self.listening() || self.desktop.link.is_some() {
            Some(40)
        } else if self.waiting() || matches!(self.phase, Phase::Published(_)) {
            Some(100)
        } else if self.desktop.notice.is_some() {
            Some(250)
        } else {
            None
        };
        if let Some(ms) = interval {
            subs.push(
                time::every(Duration::from_millis(ms)).map(|now| Input::Paper(Message::Tick(now))),
            );
        }
        Subscription::batch(subs)
    }

    pub fn has_region(&self) -> bool {
        self.region.is_some()
    }

    pub fn canvas(&self) -> Element<'_, Input> {
        Canvas::new(self).width(Fill).height(Fill).into()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::document::Document;
    use iced::{Event, Settings, keyboard, mouse};

    #[test]
    fn reopening_fits_ink_on_opposite_sides_of_an_empty_view() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("distant.paper");
        let mut app = App::open(&path, Mode::Chat).unwrap();
        app.update(Message::Stroke(vec![Point(-1200, 200), Point(-650, 300)]));
        app.update(Message::Stroke(vec![Point(1660, 240), Point(2220, 560)]));
        drop(app);

        let original = std::fs::read(&path).unwrap();
        let reopened = App::open(&path, Mode::Chat).unwrap();
        let (min, max) = reopened.sheet.paper().bounds().unwrap();
        assert!(reopened.camera.screen(min)[0] > 0.);
        assert!(reopened.camera.screen(max)[0] < SIZE.width);
        assert_eq!(std::fs::read(&path).unwrap(), original);
    }

    #[test]
    fn reopening_keeps_the_starting_view_for_a_dot_or_crossing_segment() {
        for visible in [vec![Point(40, 60)], vec![Point(-60, 250), Point(1300, 250)]] {
            let dir = tempfile::tempdir().unwrap();
            let path = dir.path().join("visible.paper");
            let mut app = App::open(&path, Mode::Chat).unwrap();
            app.update(Message::Stroke(vec![Point(-1200, 200), Point(-650, 300)]));
            app.update(Message::Stroke(visible));
            drop(app);
            let reopened = App::open(&path, Mode::Chat).unwrap();
            assert_eq!(reopened.camera.scale(), 1.);
            assert_eq!(reopened.camera.screen(Point(0, 0)), [0., 0.]);
        }
    }

    #[test]
    fn withdrawing_a_live_region_keeps_the_crop_for_a_retry() {
        let dir = tempfile::tempdir().unwrap();
        let mut app = App::open(&dir.path().join("retry.paper"), Mode::Chat).unwrap();
        app.update(Message::Stroke(vec![Point(40, 60), Point(80, 60)]));
        app.update(Message::Stroke(vec![Point(40, 200), Point(80, 200)]));
        app.update(Message::SelectRegion);
        app.update(Message::Stroke(vec![Point(10, 10), Point(95, 95)]));
        let capture = |app: &App| Document::capture(app.sheet.paper(), app.region).unwrap();
        app.phase = Phase::Published(Share::drawing(capture(&app)).unwrap());
        app.update(Message::Cancel);
        assert!(matches!(app.phase, Phase::Drawing));
        assert_eq!(capture(&app).strokes.len(), 1);
        app.update(Message::Cancel);
        assert_eq!(capture(&app).strokes.len(), 2);
    }

    #[test]
    fn canceling_an_eraser_never_expands_the_next_share() {
        let dir = tempfile::tempdir().unwrap();
        let mut app = App::open(&dir.path().join("crop.paper"), Mode::Chat).unwrap();
        app.update(Message::Stroke(vec![Point(40, 60), Point(80, 60)]));
        app.update(Message::Stroke(vec![Point(40, 200), Point(80, 200)]));
        app.update(Message::SelectRegion);
        app.update(Message::Stroke(vec![Point(10, 10), Point(95, 95)]));
        let capture = |app: &App| Document::capture(app.sheet.paper(), app.region).unwrap();
        let before = capture(&app);
        assert_eq!(before.strokes.len(), 1);
        let mut sim = iced_test::Simulator::with_size(Settings::default(), SIZE, app.view());
        sim.point_at(iced::Point::new(50., 60.));
        sim.simulate([
            Event::Keyboard(keyboard::Event::ModifiersChanged(
                keyboard::Modifiers::SHIFT,
            )),
            Event::Mouse(mouse::Event::ButtonPressed(mouse::Button::Left)),
            iced_test::simulator::press_key(
                keyboard::Key::Named(keyboard::key::Named::Escape),
                None,
            ),
            Event::Mouse(mouse::Event::ButtonReleased(mouse::Button::Left)),
        ]);
        let messages: Vec<_> = sim.into_messages().collect();
        for m in messages {
            let _ = app.handle(m);
        }
        assert_eq!(
            serde_json::to_value(capture(&app)).unwrap(),
            serde_json::to_value(before).unwrap()
        );
        app.update(Message::Cancel);
        assert_eq!(capture(&app).strokes.len(), 2);
    }

    #[test]
    fn declining_suggested_ink_retains_the_selected_region() {
        let dir = tempfile::tempdir().unwrap();
        let mut app = App::open(&dir.path().join("preview.paper"), Mode::Chat).unwrap();
        app.update(Message::Stroke(vec![Point(10, 20), Point(90, 20)]));
        app.update(Message::Stroke(vec![Point(10, 150), Point(80, 150)]));
        app.update(Message::SelectRegion);
        app.update(Message::Stroke(vec![Point(0, 0), Point(100, 60)]));
        app.review_drawing(Ok(crate::mcp::Response::Ink {
            revision: 2,
            points: vec![Point(12, 26), Point(42, 32)],
        }));
        assert!(app.previewing());
        app.update(Message::Cancel);
        assert_eq!(app.sheet.paper().revision(), 2);
        assert_eq!(
            Document::capture(app.sheet.paper(), app.region)
                .unwrap()
                .strokes
                .len(),
            1
        );
    }

    #[test]
    fn changing_the_shared_area_clears_an_old_voice_note() {
        let dir = tempfile::tempdir().unwrap();
        let mut app = App::open(&dir.path().join("voice.paper"), Mode::Chat).unwrap();
        app.desktop.words = "first note".into();
        app.update(Message::SelectRegion);
        assert!(app.desktop.words.is_empty());
        app.update(Message::Cancel);
        app.desktop.words = "second note".into();
        app.update(Message::SelectLine);
        assert!(app.desktop.words.is_empty());
    }

    #[test]
    fn a_send_shortcut_during_a_new_recording_never_uses_the_old_draft() {
        let dir = tempfile::tempdir().unwrap();
        let mut app = App::open(&dir.path().join("voice.paper"), Mode::Chat).unwrap();
        app.desktop.words = "earlier note".into();
        let _ = app.handle(Input::Press(Trigger::Pen));
        let _ = app.handle(Message::Send.into());
        assert!(app.listening());
        assert!(app.clipboard.is_none());
        let _ = app.handle(Input::Interrupt);
        assert!(!app.listening());
        assert_eq!(app.desktop.words, "earlier note");
    }
}
