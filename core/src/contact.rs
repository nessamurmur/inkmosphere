//! One pointer inks. A second finger switches to navigation until all fingers lift.
//! Hosts that can distinguish a stylus can ignore incidental fingers during its stroke.
use crate::{
    interaction::{Camera, Intent},
    paper::Point,
};

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Tool {
    Finger,
    Stylus,
    Eraser,
}

#[derive(Default)]
pub struct Contacts {
    down: Vec<(u64, [f32; 2])>,
    pen: Option<(u64, Tool)>,
    path: Vec<Point>,
    navigating: bool,
}

impl Contacts {
    pub fn active(&self) -> bool {
        !self.down.is_empty()
    }

    pub fn down_ids(&self) -> impl Iterator<Item = u64> + '_ {
        self.down.iter().map(|(id, _)| *id)
    }

    pub fn pen_tool(&self) -> Option<Tool> {
        self.pen.map(|(_, tool)| tool)
    }

    pub fn navigating(&self) -> bool {
        self.navigating
    }

    pub fn ink(&self) -> &[Point] {
        &self.path
    }

    pub fn begin(&mut self, id: u64, tool: Tool, at: [f32; 2], camera: &Camera) {
        if self.down.iter().any(|c| c.0 == id) {
            return;
        }
        self.down.push((id, at));
        if self.pen.is_some() {
            return;
        }
        self.path.clear();
        if tool != Tool::Finger {
            self.pen = Some((id, tool));
            if tool == Tool::Eraser {
                return;
            }
        } else if self.down.len() > 1 {
            self.navigating = true;
            return;
        }
        self.path.push(camera.world(at));
    }

    pub fn moved(&mut self, id: u64, at: [f32; 2], camera: &Camera) -> Option<Intent> {
        let index = self.down.iter().position(|c| c.0 == id)?;
        if self.pen == Some((id, Tool::Eraser)) {
            // Keep the initial position. Sweeping across other ink cannot erase it.
            return None;
        }
        let was = std::mem::replace(&mut self.down[index].1, at);
        if self.pen == Some((id, Tool::Stylus)) || (self.pen.is_none() && !self.navigating) {
            let point = camera.world(at);
            if self.path.last() != Some(&point) && self.path.len() < 16_384 {
                self.path.push(point);
            }
        } else if self.pen.is_none() && self.down.len() == 2 {
            let [x, y] = self.down[1 - index].1;
            let center = |[a, b]: [f32; 2]| [(a + x) / 2., (b + y) / 2.];
            let span = |[a, b]: [f32; 2]| (a - x).hypot(b - y).max(8.);
            return Some(Intent::Pinch {
                from: center(was),
                to: center(at),
                factor: span(at) / span(was),
            });
        }
        None
    }

    pub fn end(&mut self, id: u64, at: [f32; 2], camera: &Camera) -> Option<Intent> {
        let index = self.down.iter().position(|c| c.0 == id)?;
        let result = if self.pen == Some((id, Tool::Eraser)) {
            self.pen = None;
            Some(Intent::Erase(self.down[index].1))
        } else if self.pen == Some((id, Tool::Stylus)) || (self.pen.is_none() && !self.navigating) {
            self.moved(id, at, camera);
            self.pen = None;
            Some(Intent::Stroke(std::mem::take(&mut self.path)))
        } else {
            None
        };
        self.down.swap_remove(index);
        self.navigating = self.active();
        result
    }

    pub fn cancel(&mut self) {
        *self = Self::default();
    }
}
