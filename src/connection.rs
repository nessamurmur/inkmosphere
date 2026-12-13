//! The launching client owns the destination. A share ID alone never
//! transfers the picture. The client must first confirm the chat and its tools.
use serde::{Deserialize, Serialize};
use std::{
    fs::File,
    io::{self, BufRead, BufReader, BufWriter, Write},
    os::{fd::AsFd, unix::fs::FileTypeExt},
    sync::mpsc::{Receiver, SyncSender, sync_channel},
    thread,
};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Delivery {
    Queued,
    Unavailable,
    Uncertain,
    Disconnected,
}

#[derive(Deserialize)]
struct Receipt {
    id: String,
    kind: Kind,
}

#[derive(Deserialize)]
#[serde(rename_all = "lowercase")]
enum Kind {
    Claim,
    Queued,
    Unavailable,
    Uncertain,
}

#[derive(Serialize)]
#[serde(tag = "kind", rename_all = "lowercase")]
enum Frame {
    Ready,
    Offer {
        id: String,
    },
    Prompt {
        id: String,
        #[serde(flatten)]
        capture: Capture,
    },
    Cancel {
        id: String,
    },
}

#[derive(Serialize)]
struct Capture {
    scope: String,
    png: String,
    voice: String,
}

enum Phase {
    Offered(Capture),
    Sending,
    Shared,
}

pub struct Connection {
    active: Option<(String, Phase)>,
    outgoing: SyncSender<Frame>,
    incoming: Receiver<Option<Receipt>>,
}

fn pipe(stream: impl AsFd) -> io::Result<File> {
    let file = File::from(stream.as_fd().try_clone_to_owned()?);
    let kind = file.metadata()?.file_type();
    if !kind.is_fifo() && !kind.is_socket() {
        return Err(io::Error::other("Open this paper from the intended chat."));
    }
    Ok(file)
}

impl Connection {
    pub fn open() -> io::Result<Self> {
        Self::start(pipe(io::stdin())?, pipe(io::stdout())?)
    }

    fn start(input: File, output: File) -> io::Result<Self> {
        // Never block drawing on a busy plugin or a large PNG. The pipe reader
        // only queues receipts. The UI can still cancel before handling a claim.
        let (outgoing, frames) = sync_channel(8);
        let (receipts, incoming) = sync_channel(8);
        let failed = receipts.clone();
        thread::Builder::new().spawn(move || {
            let mut out = BufWriter::new(output);
            for frame in frames {
                if serde_json::to_writer(&mut out, &frame).is_err()
                    || out.write_all(b"\n").is_err()
                    || out.flush().is_err()
                {
                    let _ = failed.send(None);
                    break;
                }
            }
        })?;
        thread::Builder::new().spawn(move || {
            for line in BufReader::new(input).lines() {
                let Some(ack) = line.ok().and_then(|s| serde_json::from_str(&s).ok()) else {
                    break;
                };
                if receipts.send(Some(ack)).is_err() {
                    return;
                }
            }
            let _ = receipts.send(None);
        })?;
        let app = Self {
            outgoing,
            incoming,
            active: None,
        };
        app.send(Frame::Ready)?;
        Ok(app)
    }

    fn send(&self, frame: Frame) -> io::Result<()> {
        self.outgoing
            .try_send(frame)
            .map_err(|_| io::Error::other("The linked chat is unavailable."))
    }

    pub fn offer(&mut self, id: String, scope: &str, png: String, voice: String) -> io::Result<()> {
        self.cancel();
        self.send(Frame::Offer { id: id.clone() })?;
        self.active = Some((
            id,
            Phase::Offered(Capture {
                scope: scope.into(),
                png,
                voice,
            }),
        ));
        Ok(())
    }

    pub fn cancel(&mut self) {
        if let Some((id, _)) = self.active.take() {
            let _ = self.send(Frame::Cancel { id });
        }
    }

    pub fn poll(&mut self) -> Option<Delivery> {
        while let Ok(receipt) = self.incoming.try_recv() {
            let Some(receipt) = receipt else {
                self.active = None;
                return Some(Delivery::Disconnected);
            };
            let Some((id, phase)) = self.active.take_if(|(id, _)| *id == receipt.id) else {
                continue;
            };
            match (phase, receipt.kind) {
                (Phase::Offered(capture), Kind::Claim) => {
                    let prompt = Frame::Prompt {
                        id: receipt.id,
                        capture,
                    };
                    if self.send(prompt).is_err() {
                        return Some(Delivery::Unavailable);
                    }
                    self.active = Some((id, Phase::Sending));
                }
                (Phase::Sending, Kind::Queued) => {
                    self.active = Some((id, Phase::Shared));
                    return Some(Delivery::Queued);
                }
                (Phase::Sending, Kind::Uncertain) => return Some(Delivery::Uncertain),
                (Phase::Offered(_) | Phase::Sending, Kind::Unavailable) => {
                    return Some(Delivery::Unavailable);
                }
                (phase, _) => self.active = Some((id, phase)),
            }
        }
        None
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::{Value, json};
    use std::{
        sync::mpsc::{RecvTimeoutError, channel},
        time::{Duration, Instant},
    };

    fn pair() -> io::Result<(Connection, io::PipeWriter, Receiver<Value>)> {
        let (input, chat) = io::pipe()?;
        let (replies, output) = io::pipe()?;
        let app = Connection::start(pipe(input)?, pipe(output)?)?;
        let (sent, frames) = channel();
        thread::spawn(move || {
            for line in BufReader::new(replies).lines() {
                let message = serde_json::from_str(&line.unwrap()).unwrap();
                if sent.send(message).is_err() {
                    break;
                }
            }
        });
        assert_eq!(
            frames.recv_timeout(Duration::from_secs(5)).unwrap(),
            json!({"kind":"ready"})
        );
        Ok((app, chat, frames))
    }

    fn wait<T>(mut check: impl FnMut() -> Option<T>) -> T {
        let deadline = Instant::now() + Duration::from_secs(5);
        loop {
            if let Some(result) = check() {
                return result;
            }
            assert!(Instant::now() < deadline);
            thread::yield_now();
        }
    }

    fn frame(app: &mut Connection, frames: &Receiver<Value>) -> Value {
        wait(|| {
            assert_eq!(app.poll(), None);
            frames.try_recv().ok()
        })
    }

    #[test]
    fn a_regular_file_cannot_receive_a_picture() -> io::Result<()> {
        assert!(pipe(File::open(std::env::current_exe()?)?).is_err());
        Ok(())
    }

    #[test]
    fn only_a_live_claim_sends_one_picture_to_the_plugin() -> io::Result<()> {
        let (mut app, mut chat, frames) = pair()?;
        app.offer("old".into(), "sheet", "private".into(), "old words".into())?;
        assert_eq!(frame(&mut app, &frames), json!({"kind":"offer","id":"old"}));
        writeln!(chat, r#"{{"kind":"claim","id":"old"}}"#)?;
        app.cancel();
        assert_eq!(
            frame(&mut app, &frames),
            json!({"kind":"cancel","id":"old"})
        );

        app.offer("new".into(), "region", "png".into(), "my words".into())?;
        assert_eq!(frame(&mut app, &frames), json!({"kind":"offer","id":"new"}));
        writeln!(chat, r#"{{"kind":"claim","id":"old"}}"#)?;
        for kind in ["queued", "claim", "claim"] {
            writeln!(chat, "{}", json!({"kind":kind,"id":"new"}))?;
        }
        assert_eq!(
            frame(&mut app, &frames),
            json!({"kind":"prompt","id":"new","scope":"region","png":"png","voice":"my words"})
        );
        writeln!(chat, r#"{{"kind":"uncertain","id":"new"}}"#)?;
        assert_eq!(wait(|| app.poll()), Delivery::Uncertain);
        app.offer("retry".into(), "line", "crop".into(), "".into())?;
        assert_eq!(
            frame(&mut app, &frames),
            json!({"kind":"offer","id":"retry"})
        );
        Ok(())
    }

    #[test]
    fn a_one_shot_client_can_close_immediately_after_the_receipt() -> io::Result<()> {
        for expected in [Delivery::Queued, Delivery::Unavailable] {
            let (mut app, mut chat, frames) = pair()?;
            app.offer("line".into(), "line", "crop".into(), "".into())?;
            assert_eq!(
                frame(&mut app, &frames),
                json!({"kind":"offer","id":"line"})
            );
            if expected == Delivery::Queued {
                writeln!(chat, r#"{{"kind":"claim","id":"line"}}"#)?;
                assert_eq!(
                    frame(&mut app, &frames),
                    json!({"kind":"prompt","id":"line","scope":"line","png":"crop","voice":""})
                );
                writeln!(chat, r#"{{"kind":"queued","id":"line"}}"#)?;
            } else {
                writeln!(chat, r#"{{"kind":"unavailable","id":"line"}}"#)?;
            }
            drop(chat);
            assert_eq!(wait(|| app.poll()), expected);
            assert_eq!(wait(|| app.poll()), Delivery::Disconnected);
            drop(app);
            assert_eq!(
                frames.recv_timeout(Duration::from_secs(5)),
                Err(RecvTimeoutError::Disconnected)
            );
        }
        Ok(())
    }
}
