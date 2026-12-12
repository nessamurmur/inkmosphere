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
}

#[derive(Default)]
pub struct Contacts {
    down: Vec<(u64, [f32; 2])>,
    pen: Option<u64>,
    path: Vec<Point>,
    navigating: bool,
}

impl Contacts {
    pub fn active(&self) -> bool {
        !self.down.is_empty()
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
        if tool == Tool::Stylus {
            self.pen = Some(id);
        } else if self.down.len() > 1 {
            self.navigating = true;
            return;
        }
        self.path.push(camera.world(at));
    }

    pub fn moved(&mut self, id: u64, at: [f32; 2], camera: &Camera) -> Option<Intent> {
        let index = self.down.iter().position(|c| c.0 == id)?;
        let was = std::mem::replace(&mut self.down[index].1, at);
        if self.pen == Some(id) || (self.pen.is_none() && !self.navigating) {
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
        let draw = self.pen == Some(id) || (self.pen.is_none() && !self.navigating);
        if draw {
            self.moved(id, at, camera);
            self.pen = None;
        }
        self.down.swap_remove(index);
        self.navigating = self.active();
        draw.then(|| Intent::Stroke(std::mem::take(&mut self.path)))
    }

    pub fn cancel(&mut self) {
        *self = Self::default();
    }
}
