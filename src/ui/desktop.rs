use super::{App, Message, Phase};
use crate::{
    connection::{Connection, Delivery},
    voice::Recording,
};
use iced::{
    Task, mouse,
    time::{Duration, Instant},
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
    SwapButtons,
    Press(Trigger),
    Release(Trigger),
    Interrupt,
    CopyWords,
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

pub(super) struct Link {
    pub connection: Connection,
    pub once: bool,
    pub sending: bool,
}

#[derive(Default)]
pub(super) struct Desktop {
    pub title: Option<String>,
    pub help: bool,
    pub setting: Option<PathBuf>,
    pub swapped: bool,
    pub notice: Option<(String, Instant)>,
    pub voice: Voice,
    pub words: String,
    pub link: Option<Link>,
}

impl App {
    pub fn configure(
        &mut self,
        title: Option<String>,
        setting: PathBuf,
        once: Option<bool>,
    ) -> io::Result<()> {
        self.desktop.title = title;
        self.desktop.swapped = std::fs::read_to_string(&setting).is_ok_and(|s| s.trim() == "right");
        self.desktop.setting = Some(setting);
        if let Some(once) = once {
            self.desktop.link = Some(Link {
                connection: Connection::open()?,
                once,
                sending: false,
            });
        }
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
        let once = link.once;
        link.sending = false;
        match receipt {
            Delivery::Queued => {
                self.desktop.words.clear();
                self.notice(if once {
                    "Shared with the requesting chat"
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
                self.stop_voice();
                self.desktop.help = !self.desktop.help;
            }
            Input::SwapButtons => {
                self.desktop.swapped = !self.desktop.swapped;
                if let Some(file) = &self.desktop.setting {
                    let content = if self.desktop.swapped {
                        "right"
                    } else {
                        "middle"
                    };
                    if std::fs::write(file, content).is_err() {
                        self.notice("Button mapping changed for this session only.");
                    }
                }
            }
            Input::Press(trigger) if !self.listening() => {
                if !matches!(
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
            Input::CopyWords => self.copy_words(),
            Input::Paper(Message::Tick(now)) => {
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
                let task = self.poll_connection();
                self.poll_voice();
                return task;
            }
            Input::Paper(Message::Cancel) if self.desktop.help => self.desktop.help = false,
            Input::Paper(Message::Cancel | Message::CancelContact) if self.listening() => {
                self.stop_voice()
            }
            Input::Paper(Message::Cancel)
                if !self.desktop.words.is_empty() && !self.has_request() =>
            {
                self.desktop.words.clear();
                self.notice("Voice note cleared");
            }
            Input::Paper(message) => {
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
        matches!(self.phase, Phase::Published(_) | Phase::Waiting(..))
    }
}
