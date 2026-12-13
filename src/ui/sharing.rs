use super::{App, Phase};
use crate::{
    agent::Pending,
    document::Document,
    mcp::Response,
    paper::Change,
    selection::Selection,
    share::{Content, Share},
};
use arboard::{Clipboard, ImageData};
use base64::{Engine, engine::general_purpose::STANDARD};
use std::{borrow::Cow, io};

fn open(clipboard: &mut Option<Clipboard>) -> io::Result<&mut Clipboard> {
    match clipboard {
        Some(active) => Ok(active),
        None => Ok(clipboard.insert(Clipboard::new().map_err(io::Error::other)?)),
    }
}

impl App {
    pub(super) fn scope(&self) -> &'static str {
        if self.draft().is_some() {
            "line"
        } else if self.region.is_some() {
            "region"
        } else {
            "sheet"
        }
    }

    fn deliver(&mut self, share: &Share, png: String) -> io::Result<()> {
        let scope = self.scope();
        if let Some(link) = &mut self.desktop.link {
            link.connection
                .offer(share.id(), scope, png, self.desktop.words.clone())?;
            link.sending = true;
        } else {
            let mut request = share.prompt();
            if !self.desktop.words.is_empty() {
                request.push('\n');
                request.push_str(&self.desktop.words);
            }
            open(&mut self.clipboard)?
                .set_text(request)
                .map_err(io::Error::other)?;
            eprintln!("Copied MCP request for {scope}. Paste it in your chat within five minutes.");
            self.notice(format!(
                "Copied {scope} request. Paste in chat within 5 minutes."
            ));
        }
        Ok(())
    }

    pub(super) fn share_document(&mut self) {
        if self.region.is_none()
            && self.sheet.paper().bounds().is_none()
            && !self.desktop.words.is_empty()
        {
            if let Some(link) = &mut self.desktop.link {
                match link.connection.offer(
                    uuid::Uuid::new_v4().to_string(),
                    "voice",
                    String::new(),
                    self.desktop.words.clone(),
                ) {
                    Ok(()) => {
                        link.sending = true;
                        self.phase = Phase::SendingVoice;
                    }
                    Err(err) => self.notice(err.to_string()),
                }
            } else {
                self.copy_words();
            }
            return;
        }
        let request = Document::capture(self.sheet.paper(), self.region).and_then(|doc| {
            let png = if self.desktop.link.is_some() {
                STANDARD.encode(doc.render()?.encode_png().map_err(io::Error::other)?)
            } else {
                String::new()
            };
            let share = Share::publish(Content::Drawing(doc), &self.desktop.words)?;
            self.deliver(&share, png)?;
            Ok(share)
        });
        match request {
            Ok(share) => self.phase = Phase::Published(share),
            Err(error) => self.notice(format!("Could not share. {error}")),
        }
    }

    pub(super) fn send(&mut self) {
        let Some(draft) = self.draft().cloned() else {
            return;
        };
        let paper = self.sheet.paper();
        let request = draft
            .render_requested(paper, Some(&self.desktop.words))
            .and_then(|image| {
                let png = STANDARD.encode(image.encode_png().map_err(io::Error::other)?);
                let selection = Selection {
                    revision: draft.revision,
                    stroke_ids: [draft.target],
                    png: png.clone(),
                };
                let pending = Pending::with_voice(&self.mode, selection, &self.desktop.words)?;
                if let Some(share) = pending.share() {
                    self.deliver(share, png)?;
                }
                Ok(pending)
            });
        match request {
            Ok(pending) => self.phase = Phase::Waiting(draft, pending),
            Err(error) => self.notice(format!("Could not send. {error}")),
        }
    }

    pub(super) fn review_drawing(&mut self, result: io::Result<Response>) {
        self.phase = Phase::Drawing;
        match result.and_then(|response| match response {
            Response::Ink { revision, points } => {
                Document::preview_ink(self.sheet.paper(), self.region, revision, points).map(Some)
            }
            Response::Reply(text) => {
                self.notice(format!("Reply  ·  {text}"));
                Ok(None)
            }
        }) {
            Ok(Some(Change::Draw { points })) => {
                self.desktop.notice = None;
                self.phase = Phase::InkPreview(points);
            }
            Ok(_) => {}
            Err(error) => self.notice(format!("Cannot show this response. {error}")),
        }
    }

    pub(super) fn copy_words(&mut self) {
        if self.desktop.words.is_empty() {
            self.notice("Hold V to dictate a private note first.");
            return;
        }
        match open(&mut self.clipboard)
            .and_then(|c| c.set_text(&self.desktop.words).map_err(io::Error::other))
        {
            Ok(()) => self.notice("Voice note copied. Paste it into your chat."),
            Err(error) => self.notice(format!("Could not copy your words. {error}")),
        }
    }

    pub(super) fn withdraw_request(&mut self) {
        match &self.phase {
            Phase::Published(_) => {
                self.phase = Phase::Drawing;
                eprintln!("Request withdrawn. The selection is unchanged. Esc clears it.");
            }
            Phase::Waiting(draft, _) => {
                self.phase = Phase::Writing {
                    draft: draft.clone(),
                    needs_correction: false,
                };
                eprintln!("Request stopped. Ctrl+Enter retries. Esc discards the note.");
            }
            _ => {}
        }
    }

    pub(super) fn copy_image(&mut self) -> io::Result<()> {
        let paper = self.sheet.paper();
        let (image, scope) = match &self.phase {
            Phase::Drawing | Phase::Published(_) | Phase::InkPreview(_) => (
                Document::capture(paper, self.region)?.render()?,
                self.scope(),
            ),
            Phase::SendingVoice => return Err(io::Error::other("This message has no drawing.")),
            Phase::Selecting | Phase::Lasso => {
                return Err(io::Error::other("Finish the selection first."));
            }
            Phase::Writing { draft, .. } | Phase::Waiting(draft, _) | Phase::Preview(draft, _) => (
                draft.render_requested(paper, Some(&self.desktop.words))?,
                "circled line and note",
            ),
        };
        open(&mut self.clipboard)?
            .set_image(ImageData {
                width: image.width() as usize,
                height: image.height() as usize,
                bytes: Cow::Borrowed(image.data()),
            })
            .map_err(io::Error::other)?;
        // Retire a clipboard request only after replacing it. A standalone
        // process or separate handoff has its own lifecycle, independent of paste.
        if matches!(self.phase, Phase::Published(_))
            || matches!(&self.phase, Phase::Waiting(_, p) if p.share().is_some())
        {
            self.withdraw_request();
        }
        if self.desktop.words.is_empty() {
            self.notice(format!(
                "Copied {scope} as PNG. Paste into ChatGPT or another chat."
            ));
        } else {
            self.notice("Paste the PNG first. Ctrl+Shift+V copies your words.");
        }
        Ok(())
    }
}
