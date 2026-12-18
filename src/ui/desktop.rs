use super::{App, Message, Phase};
use crate::{
    agent::Mode,
    connection::{Connection, Delivery},
    pages,
    voice::Recording,
};
use iced::{
    Task, mouse,
    time::{Duration, Instant},
    window,
};
use std::{io, path::PathBuf};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Trigger {
    Pen,
    Dictate,
    Talk,
}

#[derive(Debug, Clone)]
pub enum Input {
    Paper(Message),
    Shortcuts,
    Browse,
    TypeName(String),
    SelectPaper(String),
    SaveCopy,
    SwapButtons,
    Press(Trigger),
    Release(Trigger),
    Interrupt,
    CopyWords,
    Tablet(super::TabletEvent),
    ShiftHeld(bool),
    WindowOpened(window::Id),
    WindowClosed(window::Id),
    WindowUnfocused,
    #[cfg(target_os = "linux")]
    WaylandSurface(Option<super::tablet::wayland::WaylandHandle>),
}

impl From<Message> for Input {
    fn from(message: Message) -> Self {
        Self::Paper(message)
    }
}

#[derive(Default)]
pub(super) enum Voice {
    #[default]
    Idle,
    Armed(Instant),
    Recording(Trigger, Recording),
    Decoding(Trigger, Recording),
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Destination {
    OpenCode,
    Request,
}

pub(super) struct Link {
    pub connection: Connection,
    pub destination: Destination,
    pub sending: bool,
}

#[derive(Default)]
pub(super) enum Panel {
    #[default]
    Canvas,
    Help,
    Papers {
        name: String,
        titles: Vec<String>,
        error: String,
    },
}

#[derive(Default)]
pub(super) struct Desktop {
    pub title: Option<String>,
    pub panel: Panel,
    pub root: PathBuf,
    pub swapped: bool,
    pub notice: Option<(String, Instant)>,
    pub voice: Voice,
    pub words: String,
    pub link: Option<Link>,
    #[cfg(target_os = "linux")]
    pub wayland: Option<super::tablet::wayland::WaylandHandle>,
}

impl App {
    pub fn configure(
        &mut self,
        title: Option<String>,
        root: PathBuf,
        destination: Option<Destination>,
    ) -> io::Result<()> {
        self.desktop.title = title;
        self.desktop.swapped =
            std::fs::read_to_string(root.join("pan-button")).is_ok_and(|s| s.trim() == "right");
        self.desktop.root = root;
        if let Some(destination) = destination {
            self.desktop.link = Some(Link {
                connection: Connection::open()?,
                destination,
                sending: false,
            });
        }
        Ok(())
    }

    pub fn title(&self) -> String {
        self.desktop.title.as_ref().map_or_else(
            || "Inkmosphere".into(),
            |name| format!("{name} · Inkmosphere"),
        )
    }

    pub(super) fn project_paper(&self) -> bool {
        self.desktop
            .link
            .as_ref()
            .is_some_and(|link| link.destination == Destination::OpenCode)
    }

    pub(super) fn sending(&self) -> bool {
        self.desktop.link.as_ref().is_some_and(|link| link.sending)
    }

    fn change_paper(&mut self, title: &str, copy: bool) -> io::Result<()> {
        let title = title.trim();
        let title = (!title.is_empty()).then_some(title);
        let root = &self.desktop.root;
        let target = pages::local(root, title, None)?;
        if copy {
            if title.is_none() || target.try_exists()? {
                return Err(io::Error::other("Choose a new name for the copy."));
            }
            pages::copy(self.sheet.path(), &target)?;
        }
        if self.sheet.path() == target {
            self.desktop.panel = Panel::Canvas;
            return Ok(());
        }
        let mut next = Self::open(&target, Mode::Chat)?;
        next.size = self.size;
        next.configure(title.map(str::to_owned), root.clone(), None)?;
        // The user may choose the paper for a waiting request. Never move
        // a draft, selection or previous share to a different journal.
        next.desktop.link = self.desktop.link.take();
        #[cfg(target_os = "linux")]
        {
            next.desktop.wayland = self.desktop.wayland;
        }
        *self = next;
        Ok(())
    }

    pub(super) fn pan_button(&self) -> mouse::Button {
        if self.desktop.swapped {
            mouse::Button::Right
        } else {
            mouse::Button::Middle
        }
    }

    pub(super) fn notice(&mut self, text: impl Into<String>) {
        self.desktop.notice = Some((text.into(), Instant::now() + Duration::from_secs(5)));
    }

    pub(super) fn listening(&self) -> bool {
        !matches!(self.desktop.voice, Voice::Idle)
    }

    fn stop_voice(&mut self) {
        if self.listening() {
            self.desktop.voice = Voice::Idle;
            self.notice("Recording canceled");
        }
    }

    fn record(&mut self, trigger: Trigger) {
        self.desktop.voice = match Recording::start() {
            Ok(recording) => Voice::Recording(trigger, recording),
            Err(error) => {
                self.notice(format!("Microphone unavailable. {error}"));
                Voice::Idle
            }
        };
    }

    fn poll_voice(&mut self) {
        let voice = &mut self.desktop.voice;
        match voice {
            Voice::Armed(start)
                if self.now.saturating_duration_since(*start) >= Duration::from_millis(220) =>
            {
                self.record(Trigger::Pen)
            }
            Voice::Recording(_, recording) => {
                if let Some(Err(error)) = recording.poll() {
                    self.desktop.voice = Voice::Idle;
                    self.notice(error.to_string());
                }
            }
            Voice::Decoding(trigger, recording) => {
                let Some(result) = recording.poll() else {
                    return;
                };
                let trigger = *trigger;
                self.desktop.voice = Voice::Idle;
                match result {
                    Ok(words) if !words.trim().is_empty() => {
                        self.desktop.words = words;
                        self.desktop.notice = None;
                        if trigger != Trigger::Dictate {
                            self.update(Message::Send);
                        }
                    }
                    Ok(_) => self.notice("No speech heard. Try again."),
                    Err(error) => self.notice(error.to_string()),
                }
            }
            _ => {}
        }
    }

    fn poll_connection(&mut self) -> Task<Input> {
        let Some(link) = &mut self.desktop.link else {
            return Task::none();
        };
        let Some(receipt) = link.connection.poll() else {
            return Task::none();
        };
        let once = link.destination == Destination::Request;
        link.sending = false;
        if matches!(self.phase, Phase::SendingVoice) {
            self.phase = Phase::Drawing;
        }
        match receipt {
            Delivery::Queued => {
                self.desktop.words.clear();
                self.notice(if once {
                    "Shared once. Ctrl+Enter copies the next request."
                } else {
                    "Queued in OpenCode"
                });
            }
            Delivery::Unavailable | Delivery::Uncertain => {
                self.withdraw_request();
                self.notice(if receipt == Delivery::Uncertain {
                    "Check the chat before retrying. Delivery is uncertain."
                } else {
                    "Could not send. Check the connection and try again."
                });
            }
            Delivery::Disconnected if !once => return iced::exit(),
            Delivery::Disconnected => {
                self.stop_voice();
                self.notice("Chat stopped waiting. Ctrl+Enter copies a request.");
            }
        }
        if once {
            self.desktop.link = None;
        }
        Task::none()
    }

    pub fn handle(&mut self, input: Input) -> Task<Input> {
        match input {
            Input::Shortcuts => {
                self.tablet.cancel();
                self.stop_voice();
                self.desktop.panel = match self.desktop.panel {
                    Panel::Canvas => Panel::Help,
                    _ => Panel::Canvas,
                };
            }
            Input::Browse => {
                if self.project_paper() {
                    self.notice("Use /paper stop, then /paper NAME in this chat.");
                } else if !matches!(self.phase, Phase::Drawing | Phase::Published(_))
                    || self.listening()
                    || self.sending()
                {
                    self.notice("Finish or cancel the current action first.");
                } else if !self.desktop.root.as_os_str().is_empty() {
                    match pages::list(&self.desktop.root) {
                        Ok(titles) => {
                            self.desktop.panel = Panel::Papers {
                                name: String::new(),
                                titles,
                                error: String::new(),
                            };
                            return iced::widget::operation::focus("paper-title");
                        }
                        Err(e) => self.notice(e.to_string()),
                    }
                }
            }
            Input::TypeName(value) => {
                if let Panel::Papers { name, error, .. } = &mut self.desktop.panel {
                    *name = value;
                    error.clear();
                }
            }
            Input::SelectPaper(_) | Input::SaveCopy => {
                if let Panel::Papers { ref name, .. } = self.desktop.panel {
                    let (title, copy) = match input {
                        Input::SelectPaper(which) => (which, false),
                        _ => (name.clone(), true),
                    };
                    if let Err(e) = self.change_paper(&title, copy)
                        && let Panel::Papers { error, .. } = &mut self.desktop.panel
                    {
                        *error = e.to_string();
                    }
                }
            }
            Input::SwapButtons => {
                self.desktop.swapped = !self.desktop.swapped;
                let root = &self.desktop.root;
                let content = if self.desktop.swapped {
                    "right"
                } else {
                    "middle"
                };
                if root.as_os_str().is_empty()
                    || std::fs::create_dir_all(root)
                        .and_then(|_| std::fs::write(root.join("pan-button"), content))
                        .is_err()
                {
                    self.notice("Button mapping changed for this session only.");
                }
            }
            Input::Press(trigger) if !self.listening() => {
                if self.sending() {
                    self.notice("Waiting for the chat to confirm delivery.");
                } else if !matches!(
                    self.phase,
                    Phase::Drawing | Phase::Published(_) | Phase::Writing { .. }
                ) {
                    self.notice("Finish the selection or review first.");
                } else if trigger == Trigger::Pen {
                    self.desktop.voice = Voice::Armed(Instant::now());
                } else {
                    self.record(trigger);
                }
            }
            Input::Press(_) => {}
            Input::Release(source) => {
                self.desktop.voice = match std::mem::take(&mut self.desktop.voice) {
                    Voice::Recording(trigger, mut recorder) if trigger == source => {
                        recorder.finish();
                        Voice::Decoding(trigger, recorder)
                    }
                    Voice::Armed(_) => Voice::Idle,
                    previous => previous,
                };
            }
            Input::Interrupt => self.stop_voice(),
            Input::ShiftHeld(shift) => self.tablet.set_shift(shift),
            Input::WindowUnfocused => {
                if self.tablet.cancel() {
                    self.stop_voice();
                }
            }
            Input::WindowOpened(_id) => {
                #[cfg(target_os = "linux")]
                {
                    return window::run(_id, |w| {
                        use window::raw_window_handle::{RawDisplayHandle, RawWindowHandle};
                        let display = match w.display_handle().ok()?.as_raw() {
                            RawDisplayHandle::Wayland(d) => d.display.as_ptr() as usize,
                            _ => return None,
                        };
                        let surface = match w.window_handle().ok()?.as_raw() {
                            RawWindowHandle::Wayland(s) => s.surface.as_ptr() as usize,
                            _ => return None,
                        };
                        Some(super::tablet::wayland::WaylandHandle { display, surface })
                    })
                    .map(Input::WaylandSurface);
                }
            }
            Input::WindowClosed(_) => {
                #[cfg(target_os = "linux")]
                {
                    self.desktop.wayland = None;
                }
                if self.tablet.cancel() {
                    self.stop_voice();
                }
            }
            #[cfg(target_os = "linux")]
            Input::WaylandSurface(handle) => {
                self.desktop.wayland = handle;
            }
            Input::Tablet(event) => {
                if !matches!(self.desktop.panel, Panel::Canvas) {
                    if self.tablet.cancel() {
                        self.stop_voice();
                    }
                    return Task::none();
                }
                let inputs = self
                    .tablet
                    .apply(event, &self.camera, self.pan_button(), self.size);
                let mut tasks = Vec::new();
                for next in inputs {
                    tasks.push(self.handle(next));
                }
                return Task::batch(tasks);
            }
            Input::CopyWords => self.copy_words(),
            Input::Paper(Message::Tick(now)) => {
                // A quick reply can already be waiting alongside the receipt.
                // Consume delivery before a preview can retire the request.
                let task = self.poll_connection();
                self.update(Message::Tick(now));
                if self
                    .desktop
                    .notice
                    .as_ref()
                    .is_some_and(|(_, deadline)| *deadline <= now)
                {
                    self.desktop.notice = None;
                }
                self.cancel_unused_link();
                self.poll_voice();
                return task;
            }
            Input::Paper(Message::Cancel) if !matches!(self.desktop.panel, Panel::Canvas) => {
                self.desktop.panel = Panel::Canvas
            }
            Input::Paper(Message::Cancel | Message::CancelContact) if self.tablet.dragging() => {
                if self.tablet.cancel_drag() {
                    self.stop_voice();
                } else {
                    self.update(Message::CancelContact);
                }
            }
            Input::Paper(Message::Cancel | Message::CancelContact) if self.listening() => {
                self.stop_voice()
            }
            Input::Paper(Message::Send) if self.listening() => {}
            Input::Paper(Message::Cancel)
                if !self.desktop.words.is_empty() && !self.has_request() =>
            {
                self.desktop.words.clear();
                self.notice("Voice note cleared");
            }
            Input::Paper(Message::Cancel)
                if self
                    .desktop
                    .link
                    .as_ref()
                    .is_some_and(|link| link.destination == Destination::Request)
                    && matches!(self.phase, Phase::Drawing)
                    && self.region.is_none() =>
            {
                return iced::exit();
            }
            Input::Paper(message) => {
                if matches!(message, Message::Cancel | Message::CancelContact)
                    && self.tablet.cancel_drag()
                {
                    self.stop_voice();
                }
                if !matches!(message, Message::Resize(_)) {
                    self.stop_voice();
                    self.desktop.notice = None;
                }
                self.update(message);
            }
        }
        self.cancel_unused_link();
        Task::none()
    }

    fn cancel_unused_link(&mut self) {
        if !self.has_request()
            && let Some(link) = &mut self.desktop.link
        {
            link.connection.cancel();
            link.sending = false;
        }
    }

    fn has_request(&self) -> bool {
        matches!(
            self.phase,
            Phase::Published(_) | Phase::Waiting(..) | Phase::SendingVoice
        )
    }
}
