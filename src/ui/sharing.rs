use super::{App, Phase};
use crate::{document::Document, share::Share};
use arboard::{Clipboard, ImageData};
use std::{borrow::Cow, io};

fn open(clipboard: &mut Option<Clipboard>) -> io::Result<&mut Clipboard> {
    match clipboard {
        Some(active) => Ok(active),
        None => Ok(clipboard.insert(Clipboard::new().map_err(io::Error::other)?)),
    }
}

pub(super) fn copy_request(clipboard: &mut Option<Clipboard>, share: &Share, scope: &str) -> bool {
    match open(clipboard).and_then(|c| c.set_text(share.prompt()).map_err(io::Error::other)) {
        Ok(()) => {
            eprintln!("Copied MCP request for {scope}. Nothing sent to a chat.");
            eprintln!(
                "Paste in your current coding conversation. Keep the paper open. Expires in five minutes."
            );
            eprintln!("No tool available? Ctrl+Shift+C copies the same ink as a PNG.");
            true
        }
        Err(err) => {
            eprintln!(
                "No request copied. {err} Ctrl+Enter retries. Check the clipboard before pasting."
            );
            false
        }
    }
}

impl App {
    fn scope(&self) -> &'static str {
        if self.region.is_some() {
            "region"
        } else {
            "sheet"
        }
    }

    pub(super) fn share_document(&mut self) {
        let request = Document::capture(self.sheet.paper(), self.region).and_then(Share::drawing);
        match request {
            Ok(share) => {
                let scope = self.scope();
                if copy_request(&mut self.clipboard, &share, scope) {
                    self.phase = Phase::Published(share);
                }
            }
            Err(error) => {
                eprintln!("No request copied. {error} Check the clipboard before pasting.")
            }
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
            Phase::Drawing | Phase::Published(_) => (
                Document::capture(paper, self.region)?.render()?,
                self.scope(),
            ),
            Phase::Selecting | Phase::Lasso => {
                return Err(io::Error::other("Finish the selection first."));
            }
            Phase::Writing { draft, .. } | Phase::Waiting(draft, _) | Phase::Preview(draft, _) => {
                (draft.render(paper)?, "circled line and note")
            }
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
        eprintln!("Copied PNG of {scope}. Paste in the conversation you choose.");
        Ok(())
    }
}
