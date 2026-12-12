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

pub(super) fn recopy(clipboard: &mut Option<Clipboard>, share: &Share) -> bool {
    match open(clipboard).and_then(|c| c.set_text(share.prompt()).map_err(io::Error::other)) {
        Ok(()) => {
            eprintln!("Paste in your current coding conversation. Esc stops sharing.");
            true
        }
        Err(err) => {
            eprintln!("Clipboard unavailable. {err} Ctrl+Enter retries.");
            false
        }
    }
}

impl App {
    pub(super) fn share_document(&mut self, image_only: bool) {
        if let Err(error) = self.copy_document(image_only) {
            eprintln!("Cannot share this ink. {error}");
        }
    }

    fn copy_document(&mut self, image_only: bool) -> io::Result<()> {
        let doc = Document::capture(self.sheet.paper(), self.region)?;
        if image_only {
            let image = doc.render()?;
            open(&mut self.clipboard)?
                .set_image(ImageData {
                    width: image.width() as usize,
                    height: image.height() as usize,
                    bytes: Cow::Borrowed(image.data()),
                })
                .map_err(io::Error::other)?;
            eprintln!("Image copied. Paste in the conversation you choose.");
        } else {
            let revision = doc.revision;
            let scope = if self.region.is_some() {
                "region"
            } else {
                "sheet"
            };
            let share = Share::drawing(doc)?;
            if recopy(&mut self.clipboard, &share) {
                eprintln!("Shared {scope} at revision {revision} for five minutes.");
                self.phase = Phase::Published(share);
            }
        }
        Ok(())
    }
}
