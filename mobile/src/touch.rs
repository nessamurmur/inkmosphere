use inkmosphere_core::{
    contact::{Contacts, Tool},
    interaction::{Camera, Intent},
    paper::Point,
};

#[derive(Clone, Copy)]
pub struct Pointer {
    pub id: u64,
    pub tool: Tool,
    pub at: [f32; 2],
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Phase {
    Down(u64),
    Move,
    Up(u64),
    Cancel,
}

fn find(pointers: &[Pointer], id: u64) -> Option<Pointer> {
    pointers.iter().find(|p| p.id == id).copied()
}

#[derive(Clone, Copy)]
enum Direction {
    Up,
    Left,
    Right,
}

// All three fingers must start together and follow the same direction.
// Once ruled out, a direction cannot become eligible again mid-gesture.
#[derive(Default)]
struct Swipe {
    start: u64,
    origins: Vec<Pointer>,
    directions: Vec<Direction>,
}

impl Swipe {
    fn update(&mut self, phase: Phase, time: u64, pointers: &[Pointer]) {
        if self.directions.is_empty() {
            return;
        }
        let elapsed = time.saturating_sub(self.start);
        if let Phase::Down(id) = phase {
            if elapsed > 220 || self.origins.len() >= 3 {
                self.directions.clear();
                return;
            }
            self.origins.push(find(pointers, id).unwrap());
        }
        let lifting = matches!(phase, Phase::Up(_));
        let armed = self.origins.len() == 3;
        if elapsed > 1200 || (!armed && lifting) {
            self.directions.clear();
            return;
        }
        self.directions.retain(|direction| {
            pointers.iter().all(|p| {
                let Some(first) = find(&self.origins, p.id) else {
                    return false;
                };
                let dx = p.at[0] - first.at[0];
                let dy = p.at[1] - first.at[1];
                let (along, across) = match direction {
                    Direction::Up => (-dy, dx),
                    Direction::Left => (-dx, dy),
                    Direction::Right => (dx, dy),
                };
                let starting = !armed || matches!(phase, Phase::Down(_));
                p.tool == Tool::Finger
                    && if starting {
                        dx.hypot(dy) <= 10.
                    } else {
                        across.abs() <= 44. && along >= if lifting { 80. } else { -10. }
                    }
            })
        });
    }
}

#[derive(Default)]
pub(crate) struct Touch {
    contacts: Contacts,
    previous: Vec<Pointer>,
    swipe: Swipe,
    time: u64,
}

impl Touch {
    pub fn ink(&self) -> &[Point] {
        self.contacts.ink()
    }

    pub fn active(&self) -> bool {
        self.contacts.active()
    }

    fn matches(&self, phase: Phase, pointers: &[Pointer]) -> bool {
        if pointers.is_empty() || pointers.len() > 32 {
            return false;
        }
        if let Phase::Down(id) | Phase::Up(id) = phase
            && find(pointers, id).is_none()
        {
            return false;
        }
        let adding = matches!(phase, Phase::Down(_));
        pointers.len() == self.previous.len() + usize::from(adding)
            && pointers.iter().enumerate().all(|(i, p)| {
                p.at.iter().all(|value| value.is_finite())
                    && find(&pointers[..i], p.id).is_none()
                    && match find(&self.previous, p.id) {
                        Some(prior) => prior.tool == p.tool && phase != Phase::Down(p.id),
                        None => phase == Phase::Down(p.id),
                    }
            })
    }

    pub fn update(
        &mut self,
        phase: Phase,
        time: u64,
        pointers: &[Pointer],
        view: &mut Camera,
    ) -> Option<Intent> {
        if phase == Phase::Cancel || time < self.time || !self.matches(phase, pointers) {
            *self = Self::default();
            return None;
        }
        if !self.contacts.active() {
            self.swipe = Swipe {
                start: time,
                directions: vec![Direction::Up, Direction::Left, Direction::Right],
                origins: Vec::new(),
            };
        }
        self.time = time;
        self.swipe.update(phase, time, pointers);
        let mut result = None;
        match phase {
            Phase::Down(id) => {
                let p = find(pointers, id).unwrap();
                self.contacts.begin(id, p.tool, p.at, view);
            }
            Phase::Move
                if pointers.len() == 2 && pointers.iter().all(|p| p.tool == Tool::Finger) =>
            {
                // A MotionEvent moves both pointers in a single frame. Applying
                // two independent pinches would drift while panning.
                if self.swipe.origins.len() < 3 {
                    pinch(view, &self.previous, pointers);
                }
            }
            Phase::Move => {
                for p in pointers {
                    self.contacts.moved(p.id, p.at, view);
                }
            }
            Phase::Up(id) => {
                let p = find(pointers, id).unwrap();
                result = self.contacts.end(id, p.at, view);
                if !self.contacts.active()
                    && let [direction] = self.swipe.directions[..]
                {
                    result = Some(match direction {
                        Direction::Up => Intent::Send,
                        Direction::Left => Intent::Undo,
                        Direction::Right => Intent::Redo,
                    });
                }
            }
            Phase::Cancel => unreachable!(),
        }
        self.previous.clear();
        self.previous.extend(
            pointers
                .iter()
                .copied()
                .filter(|p| phase != Phase::Up(p.id)),
        );
        result
    }
}

fn pinch(view: &mut Camera, before: &[Pointer], after: &[Pointer]) {
    let pair = |moves: &[Pointer]| {
        let [a, b] = moves[0].at;
        let [x, y] = moves[1].at;
        ([(a + x) / 2., (b + y) / 2.], (a - x).hypot(b - y).max(8.))
    };
    let (from, old) = pair(before);
    let (to, new) = pair(after);
    view.pinch(from, to, new / old);
}
