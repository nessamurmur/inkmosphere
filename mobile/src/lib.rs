//! Native touch and private storage for hosts without a sheet subprocess.
mod journal;
mod touch;

pub use inkmosphere_core::{contact::Tool, document::Document, paper::Point};
use inkmosphere_core::{
    interaction::{Camera, Intent},
    paper::{Change, Event, Paper},
};
pub use journal::Journal;
use std::{io, path::Path};
use touch::Touch;
pub use touch::{Phase, Pointer};

pub struct Surface {
    journal: Journal,
    touch: Touch,
    camera: Camera,
}

impl Surface {
    pub fn open(path: &Path) -> io::Result<Self> {
        Ok(Self {
            journal: Journal::open(path)?,
            touch: Touch::default(),
            camera: Camera::default(),
        })
    }

    pub fn paper(&self) -> &Paper {
        self.journal.paper()
    }
    pub fn camera(&self) -> &Camera {
        &self.camera
    }
    pub fn ink(&self) -> &[Point] {
        self.touch.ink()
    }

    pub fn fit(&mut self, size: [f32; 2]) {
        self.touch = Touch::default();
        self.camera.fit(self.journal.paper(), size);
    }

    /// Coordinates use logical display units. Each frame includes every
    /// active contact, including the contact being lifted in an Up frame.
    pub fn input(
        &mut self,
        phase: Phase,
        time_ms: u64,
        pointers: &[Pointer],
    ) -> io::Result<Option<Document>> {
        let change = match self
            .touch
            .update(phase, time_ms, pointers, &mut self.camera)
        {
            Some(Intent::Stroke(points)) => Some(Change::Draw { points }),
            Some(Intent::Erase(at)) => self.camera.erase(self.paper(), at),
            Some(Intent::Undo) => self.paper().undo(),
            Some(Intent::Redo) => self.paper().redo(),
            Some(Intent::Send) => return self.share(),
            _ => None,
        };
        if let Some(change) = change {
            self.journal
                .commit(Event::new(self.paper().revision(), change))?;
        }
        Ok(None)
    }

    /// A host may also map a deliberate keyboard shortcut to this action.
    pub fn share(&self) -> io::Result<Option<Document>> {
        if self.touch.active() || self.paper().strokes().next().is_none() {
            return Ok(None);
        }
        Document::capture(self.paper(), None).map(Some)
    }
}
