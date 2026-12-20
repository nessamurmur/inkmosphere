use super::{Input, Message, Trigger};
use crate::paper::Point;
use iced::mouse;
use inkmosphere_core::interaction::Camera;

pub const BTN_TOUCH: u32 = 0x14a;
pub const BTN_STYLUS: u32 = 0x14b;
pub const BTN_STYLUS2: u32 = 0x14c;
const BTN_RIGHT: u32 = 0x111;
const BTN_MIDDLE: u32 = 0x112;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum ToolKind {
    #[default]
    Pen,
    Eraser,
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub enum TabletEvent {
    ProximityIn {
        tool: ToolKind,
    },
    Hover {
        position: [f32; 2],
    },
    TipDown {
        tool: ToolKind,
        position: [f32; 2],
    },
    TipMove {
        position: [f32; 2],
    },
    TipUp {
        position: [f32; 2],
    },
    Button {
        button: u32,
        pressed: bool,
        position: Option<[f32; 2]>,
    },
    ProximityOut,
}

#[derive(Default)]
enum TabletDrag {
    #[default]
    Idle,
    Ink(Vec<Point>),
    Erase([f32; 2]),
    Pan([f32; 2]),
    Hold,
}

#[derive(Default)]
pub struct TabletState {
    in_proximity: bool,
    tool: ToolKind,
    position: Option<[f32; 2]>,
    drag: TabletDrag,
    shift_held: bool,
}

fn map_button(button: u32) -> Option<mouse::Button> {
    match button {
        BTN_STYLUS | BTN_MIDDLE => Some(mouse::Button::Middle),
        BTN_STYLUS2 | BTN_RIGHT => Some(mouse::Button::Right),
        _ => None,
    }
}

fn in_bounds(at: [f32; 2], bounds: [f32; 2]) -> bool {
    at[0] >= 0. && at[1] >= 0. && at[0] <= bounds[0] && at[1] <= bounds[1]
}

impl TabletState {
    pub fn active(&self) -> bool {
        self.in_proximity || !matches!(self.drag, TabletDrag::Idle)
    }

    pub fn in_proximity(&self) -> bool {
        self.in_proximity
    }

    pub fn has_position(&self) -> bool {
        self.position.is_some()
    }

    pub fn tool(&self) -> ToolKind {
        self.tool
    }

    pub fn dragging(&self) -> bool {
        !matches!(self.drag, TabletDrag::Idle)
    }

    pub fn holding(&self) -> bool {
        matches!(self.drag, TabletDrag::Hold)
    }

    pub fn panning(&self) -> bool {
        matches!(self.drag, TabletDrag::Pan(_))
    }

    pub fn ink(&self) -> &[Point] {
        match &self.drag {
            TabletDrag::Ink(path) => path,
            _ => &[],
        }
    }

    pub fn set_shift(&mut self, shift: bool) {
        self.shift_held = shift;
    }

    pub fn cancel_drag(&mut self) -> bool {
        let was_hold = matches!(self.drag, TabletDrag::Hold);
        self.drag = TabletDrag::Idle;
        was_hold
    }

    pub fn cancel(&mut self) -> bool {
        let was_hold = self.cancel_drag();
        self.in_proximity = false;
        self.position = None;
        was_hold
    }

    pub fn apply(
        &mut self,
        event: TabletEvent,
        camera: &Camera,
        pan_button: mouse::Button,
        bounds: [f32; 2],
    ) -> Vec<Input> {
        let mut out = Vec::new();
        match event {
            TabletEvent::ProximityIn { tool } => {
                self.in_proximity = true;
                self.tool = tool;
            }
            TabletEvent::Hover { position } => {
                self.position = Some(position);
                if let TabletDrag::Pan(last) = &mut self.drag {
                    let delta = [position[0] - last[0], position[1] - last[1]];
                    *last = position;
                    out.push(Input::Paper(Message::Pan(delta)));
                }
            }
            TabletEvent::TipDown { tool, position } => {
                self.in_proximity = true;
                self.tool = tool;
                self.position = Some(position);
                if matches!(self.drag, TabletDrag::Hold) {
                    self.drag = TabletDrag::Idle;
                    out.push(Input::Interrupt);
                    return out;
                }
                if !matches!(self.drag, TabletDrag::Idle) || !in_bounds(position, bounds) {
                    return out;
                }
                self.drag = if tool == ToolKind::Eraser || self.shift_held {
                    TabletDrag::Erase(position)
                } else {
                    TabletDrag::Ink(vec![camera.world(position)])
                };
            }
            TabletEvent::TipMove { position } => {
                self.position = Some(position);
                match &mut self.drag {
                    TabletDrag::Ink(path) => {
                        let point = camera.world(position);
                        if path.last() != Some(&point) && path.len() < 16_384 {
                            path.push(point);
                        }
                    }
                    TabletDrag::Pan(last) => {
                        let delta = [position[0] - last[0], position[1] - last[1]];
                        *last = position;
                        out.push(Input::Paper(Message::Pan(delta)));
                    }
                    _ => {}
                }
            }
            TabletEvent::TipUp { position } => {
                self.position = Some(position);
                match std::mem::take(&mut self.drag) {
                    TabletDrag::Ink(mut path) => {
                        let point = camera.world(position);
                        if path.last() != Some(&point) && path.len() < 16_384 {
                            path.push(point);
                        }
                        out.push(Input::Paper(Message::Stroke(path)));
                    }
                    TabletDrag::Erase(at) => {
                        out.push(Input::Paper(Message::Erase(at)));
                    }
                    other => {
                        self.drag = other;
                    }
                }
            }
            TabletEvent::Button {
                button,
                pressed,
                position,
            } => {
                if let Some(pos) = position {
                    self.position = Some(pos);
                }
                let Some(mapped) = map_button(button) else {
                    return out;
                };
                if pressed {
                    if matches!(self.drag, TabletDrag::Hold) {
                        self.drag = TabletDrag::Idle;
                        out.push(Input::Interrupt);
                        return out;
                    }
                    if !matches!(self.drag, TabletDrag::Idle) {
                        return out;
                    }
                    let Some(at) = self.position.filter(|p| in_bounds(*p, bounds)) else {
                        return out;
                    };
                    if mapped == pan_button {
                        self.drag = TabletDrag::Pan(at);
                    } else if matches!(mapped, mouse::Button::Right | mouse::Button::Middle)
                        && !self.shift_held
                    {
                        self.drag = TabletDrag::Hold;
                        out.push(Input::Press(Trigger::Pen));
                    }
                } else {
                    match (mapped, std::mem::take(&mut self.drag)) {
                        (b, TabletDrag::Pan(_)) if b == pan_button => {}
                        (b @ (mouse::Button::Right | mouse::Button::Middle), TabletDrag::Hold)
                            if b != pan_button =>
                        {
                            out.push(Input::Release(Trigger::Pen));
                        }
                        (_, other) => {
                            self.drag = other;
                        }
                    }
                }
            }
            TabletEvent::ProximityOut => {
                self.in_proximity = false;
                self.position = None;
                match std::mem::take(&mut self.drag) {
                    TabletDrag::Ink(path) if !path.is_empty() => {
                        out.push(Input::Paper(Message::Stroke(path)));
                    }
                    TabletDrag::Hold => {
                        out.push(Input::Interrupt);
                    }
                    _ => {}
                }
            }
        }
        out
    }
}

#[cfg(target_os = "linux")]
pub mod wayland {
    use super::{TabletEvent, ToolKind};
    use iced::Subscription;
    use iced::futures::{SinkExt, channel::mpsc};
    use rustix::event::{PollFd, PollFlags, Timespec, poll};
    use rustix::fd::OwnedFd;
    use std::collections::HashMap;
    use std::io::Write;
    use std::os::fd::FromRawFd;
    use std::thread;
    use wayland_backend::client::ObjectId;
    use wayland_backend::sys::client::Backend as SysBackend;
    use wayland_client::{
        Connection, Dispatch, EventQueue, Proxy, QueueHandle, WEnum,
        protocol::{
            wl_registry::{self, WlRegistry},
            wl_seat::{self, WlSeat},
            wl_surface::WlSurface,
        },
    };
    use wayland_protocols::wp::tablet::zv2::client::{
        zwp_tablet_manager_v2::ZwpTabletManagerV2,
        zwp_tablet_pad_group_v2::{self, ZwpTabletPadGroupV2},
        zwp_tablet_pad_ring_v2::{self, ZwpTabletPadRingV2},
        zwp_tablet_pad_strip_v2::{self, ZwpTabletPadStripV2},
        zwp_tablet_pad_v2::{self, ZwpTabletPadV2},
        zwp_tablet_seat_v2::{self, ZwpTabletSeatV2},
        zwp_tablet_tool_v2::{self, ZwpTabletToolV2},
        zwp_tablet_v2::ZwpTabletV2,
    };

    #[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
    pub struct WaylandHandle {
        pub display: usize,
        pub surface: usize,
    }

    #[derive(Debug, Clone)]
    pub enum TargetSurface {
        ForeignPtr(usize),
        ObjectId(ObjectId),
    }

    impl TargetSurface {
        fn matches(&self, surface: &WlSurface) -> bool {
            match self {
                Self::ForeignPtr(ptr) => surface.id().as_ptr() as usize == *ptr,
                Self::ObjectId(id) => surface.id() == *id,
            }
        }
    }

    #[derive(Default)]
    struct PendingTool {
        kind: ToolKind,
        on_target: bool,
        tip_down: bool,
        position: Option<[f32; 2]>,
        pending_prox_in: Option<bool>,
        pending_prox_out: bool,
        pending_motion: Option<[f32; 2]>,
        pending_down: bool,
        pending_up: bool,
        pending_buttons: Vec<(u32, bool)>,
    }

    impl PendingTool {
        fn flush_frame(&mut self, out: &mut Vec<TabletEvent>) {
            if let Some(matched) = self.pending_prox_in.take() {
                if matched {
                    self.on_target = true;
                    out.push(TabletEvent::ProximityIn { tool: self.kind });
                } else if self.on_target {
                    self.leave_surface(out);
                }
            }

            if !self.on_target {
                self.clear_pending();
                return;
            }

            let moved = self.pending_motion.take();
            if let Some(pos) = moved {
                self.position = Some(pos);
            }

            let down = std::mem::take(&mut self.pending_down);
            let up = std::mem::take(&mut self.pending_up);

            match (down, up) {
                (true, true) => {
                    if let Some(pos) = self.position {
                        out.push(TabletEvent::TipDown {
                            tool: self.kind,
                            position: pos,
                        });
                        out.push(TabletEvent::TipUp { position: pos });
                    }
                    self.tip_down = false;
                }
                (true, false) => {
                    self.tip_down = true;
                    if let Some(pos) = self.position {
                        out.push(TabletEvent::TipDown {
                            tool: self.kind,
                            position: pos,
                        });
                    }
                }
                (false, true) => {
                    if self.tip_down {
                        if let Some(pos) = self.position {
                            out.push(TabletEvent::TipUp { position: pos });
                        }
                        self.tip_down = false;
                    }
                }
                (false, false) => {
                    if let Some(pos) = moved {
                        if self.tip_down {
                            out.push(TabletEvent::TipMove { position: pos });
                        } else {
                            out.push(TabletEvent::Hover { position: pos });
                        }
                    }
                }
            }

            if std::mem::take(&mut self.pending_prox_out) {
                // Compositors synthesize button releases in the same frame as proximity_out.
                // Drop them so proximity loss interrupts an active hold instead of releasing it.
                self.pending_buttons.clear();
                self.leave_surface(out);
                return;
            }

            for (button, pressed) in self.pending_buttons.drain(..) {
                out.push(TabletEvent::Button {
                    button,
                    pressed,
                    position: self.position,
                });
            }
        }

        fn leave_surface(&mut self, out: &mut Vec<TabletEvent>) {
            if self.tip_down {
                if let Some(pos) = self.position {
                    out.push(TabletEvent::TipUp { position: pos });
                }
                self.tip_down = false;
            }
            self.on_target = false;
            self.position = None;
            out.push(TabletEvent::ProximityOut);
        }

        fn clear_pending(&mut self) {
            self.pending_prox_in = None;
            self.pending_prox_out = false;
            self.pending_motion = None;
            self.pending_down = false;
            self.pending_up = false;
            self.pending_buttons.clear();
        }
    }

    pub struct TabletWaylandState {
        target: TargetSurface,
        manager: Option<ZwpTabletManagerV2>,
        seats: Vec<WlSeat>,
        tablet_seats: Vec<ZwpTabletSeatV2>,
        tools: HashMap<ObjectId, PendingTool>,
        events: Vec<TabletEvent>,
    }

    impl TabletWaylandState {
        pub fn new(target: TargetSurface) -> Self {
            Self {
                target,
                manager: None,
                seats: Vec::new(),
                tablet_seats: Vec::new(),
                tools: HashMap::new(),
                events: Vec::new(),
            }
        }

        pub fn take_events(&mut self) -> Vec<TabletEvent> {
            std::mem::take(&mut self.events)
        }

        pub fn any_in_proximity(&self) -> bool {
            self.tools.values().any(|t| t.on_target)
        }

        fn destroy_proxies(&mut self) {
            for seat in self.tablet_seats.drain(..) {
                seat.destroy();
            }
            if let Some(manager) = self.manager.take() {
                manager.destroy();
            }
        }

        fn bind_tablet_seats(&mut self, qh: &QueueHandle<Self>) {
            let Some(manager) = self.manager.as_ref() else {
                return;
            };
            while let Some(seat) = self.seats.pop() {
                let tablet_seat = manager.get_tablet_seat(&seat, qh, ());
                self.tablet_seats.push(tablet_seat);
            }
        }
    }

    impl Dispatch<WlRegistry, ()> for TabletWaylandState {
        fn event(
            state: &mut Self,
            registry: &WlRegistry,
            event: wl_registry::Event,
            _: &(),
            _: &Connection,
            qh: &QueueHandle<Self>,
        ) {
            if let wl_registry::Event::Global {
                name,
                interface,
                version,
            } = event
            {
                match interface.as_str() {
                    "wl_seat" => {
                        let seat = registry.bind::<WlSeat, _, _>(name, version.min(1), qh, ());
                        state.seats.push(seat);
                        state.bind_tablet_seats(qh);
                    }
                    "zwp_tablet_manager_v2" => {
                        let mgr =
                            registry.bind::<ZwpTabletManagerV2, _, _>(name, version.min(1), qh, ());
                        state.manager = Some(mgr);
                        state.bind_tablet_seats(qh);
                    }
                    _ => {}
                }
            }
        }
    }

    impl Dispatch<WlSeat, ()> for TabletWaylandState {
        fn event(
            _: &mut Self,
            _: &WlSeat,
            _: wl_seat::Event,
            _: &(),
            _: &Connection,
            _: &QueueHandle<Self>,
        ) {
        }
    }

    impl Dispatch<ZwpTabletManagerV2, ()> for TabletWaylandState {
        fn event(
            _: &mut Self,
            _: &ZwpTabletManagerV2,
            _: wayland_protocols::wp::tablet::zv2::client::zwp_tablet_manager_v2::Event,
            _: &(),
            _: &Connection,
            _: &QueueHandle<Self>,
        ) {
        }
    }

    impl Dispatch<ZwpTabletSeatV2, ()> for TabletWaylandState {
        fn event(
            state: &mut Self,
            _: &ZwpTabletSeatV2,
            event: zwp_tablet_seat_v2::Event,
            _: &(),
            _: &Connection,
            _: &QueueHandle<Self>,
        ) {
            if let zwp_tablet_seat_v2::Event::ToolAdded { id } = event {
                state.tools.insert(id.id(), PendingTool::default());
            }
        }

        wayland_client::event_created_child!(TabletWaylandState, ZwpTabletSeatV2, [
            zwp_tablet_seat_v2::EVT_TABLET_ADDED_OPCODE => (ZwpTabletV2, ()),
            zwp_tablet_seat_v2::EVT_TOOL_ADDED_OPCODE => (ZwpTabletToolV2, ()),
            zwp_tablet_seat_v2::EVT_PAD_ADDED_OPCODE => (ZwpTabletPadV2, ()),
        ]);
    }

    impl Dispatch<ZwpTabletV2, ()> for TabletWaylandState {
        fn event(
            _: &mut Self,
            _: &ZwpTabletV2,
            _: wayland_protocols::wp::tablet::zv2::client::zwp_tablet_v2::Event,
            _: &(),
            _: &Connection,
            _: &QueueHandle<Self>,
        ) {
        }
    }

    impl Dispatch<ZwpTabletPadV2, ()> for TabletWaylandState {
        fn event(
            _: &mut Self,
            _: &ZwpTabletPadV2,
            _: zwp_tablet_pad_v2::Event,
            _: &(),
            _: &Connection,
            _: &QueueHandle<Self>,
        ) {
        }

        wayland_client::event_created_child!(TabletWaylandState, ZwpTabletPadV2, [
            zwp_tablet_pad_v2::EVT_GROUP_OPCODE => (ZwpTabletPadGroupV2, ()),
        ]);
    }

    impl Dispatch<ZwpTabletPadGroupV2, ()> for TabletWaylandState {
        fn event(
            _: &mut Self,
            _: &ZwpTabletPadGroupV2,
            _: zwp_tablet_pad_group_v2::Event,
            _: &(),
            _: &Connection,
            _: &QueueHandle<Self>,
        ) {
        }

        wayland_client::event_created_child!(TabletWaylandState, ZwpTabletPadGroupV2, [
            zwp_tablet_pad_group_v2::EVT_RING_OPCODE => (ZwpTabletPadRingV2, ()),
            zwp_tablet_pad_group_v2::EVT_STRIP_OPCODE => (ZwpTabletPadStripV2, ()),
        ]);
    }

    impl Dispatch<ZwpTabletPadRingV2, ()> for TabletWaylandState {
        fn event(
            _: &mut Self,
            _: &ZwpTabletPadRingV2,
            _: zwp_tablet_pad_ring_v2::Event,
            _: &(),
            _: &Connection,
            _: &QueueHandle<Self>,
        ) {
        }
    }

    impl Dispatch<ZwpTabletPadStripV2, ()> for TabletWaylandState {
        fn event(
            _: &mut Self,
            _: &ZwpTabletPadStripV2,
            _: zwp_tablet_pad_strip_v2::Event,
            _: &(),
            _: &Connection,
            _: &QueueHandle<Self>,
        ) {
        }
    }

    impl Dispatch<ZwpTabletToolV2, ()> for TabletWaylandState {
        fn event(
            state: &mut Self,
            tool: &ZwpTabletToolV2,
            event: zwp_tablet_tool_v2::Event,
            _: &(),
            _: &Connection,
            _: &QueueHandle<Self>,
        ) {
            let entry = state.tools.entry(tool.id()).or_default();
            match event {
                zwp_tablet_tool_v2::Event::Type { tool_type } => {
                    entry.kind = match tool_type {
                        WEnum::Value(zwp_tablet_tool_v2::Type::Eraser) => ToolKind::Eraser,
                        _ => ToolKind::Pen,
                    };
                }
                zwp_tablet_tool_v2::Event::ProximityIn { surface, .. } => {
                    entry.pending_prox_in = Some(state.target.matches(&surface));
                }
                zwp_tablet_tool_v2::Event::ProximityOut => {
                    entry.pending_prox_out = true;
                }
                zwp_tablet_tool_v2::Event::Motion { x, y } => {
                    entry.pending_motion = Some([x as f32, y as f32]);
                }
                zwp_tablet_tool_v2::Event::Down { .. } => {
                    entry.pending_down = true;
                }
                zwp_tablet_tool_v2::Event::Up => {
                    entry.pending_up = true;
                }
                zwp_tablet_tool_v2::Event::Button {
                    button,
                    state: btn_state,
                    ..
                } => {
                    let pressed = matches!(
                        btn_state,
                        WEnum::Value(zwp_tablet_tool_v2::ButtonState::Pressed)
                    );
                    entry.pending_buttons.push((button, pressed));
                }
                zwp_tablet_tool_v2::Event::Frame { .. } => {
                    entry.flush_frame(&mut state.events);
                }
                zwp_tablet_tool_v2::Event::Removed => {
                    if let Some(mut removed) = state.tools.remove(&tool.id())
                        && removed.on_target
                    {
                        removed.leave_surface(&mut state.events);
                    }
                    tool.destroy();
                }
                _ => {}
            }
        }
    }

    pub fn attach_registry(
        conn: &Connection,
        target: TargetSurface,
    ) -> (EventQueue<TabletWaylandState>, TabletWaylandState) {
        let event_queue = conn.new_event_queue::<TabletWaylandState>();
        let qh = event_queue.handle();
        let display = conn.display();
        let _registry = display.get_registry(&qh, ());
        let state = TabletWaylandState::new(target);
        (event_queue, state)
    }

    pub fn run_on_connection<F>(
        conn: Connection,
        target: TargetSurface,
        stop_fd: OwnedFd,
        mut emit: F,
    ) where
        F: FnMut(TabletEvent) -> bool,
    {
        let (mut event_queue, mut state) = attach_registry(&conn, target);
        let _ = conn.flush();
        let mut initial_globals_checked = false;

        loop {
            if event_queue.dispatch_pending(&mut state).is_err() {
                break;
            }
            for ev in state.take_events() {
                if !emit(ev) {
                    state.destroy_proxies();
                    let _ = conn.flush();
                    return;
                }
            }
            let _ = conn.flush();

            let Some(guard) = event_queue.prepare_read() else {
                continue;
            };
            let wl_fd = guard.connection_fd();
            let mut fds = [
                PollFd::new(&wl_fd, PollFlags::IN),
                PollFd::new(&stop_fd, PollFlags::IN),
            ];
            let timeout = if state.any_in_proximity() {
                Timespec {
                    tv_sec: 0,
                    tv_nsec: 4_000_000, // 4 ms while pen is in proximity
                }
            } else {
                Timespec {
                    tv_sec: 0,
                    tv_nsec: 25_000_000, // 25 ms when idle
                }
            };
            match poll(&mut fds, Some(&timeout)) {
                Ok(_) => {
                    if fds[1].revents().contains(PollFlags::IN)
                        || fds[1].revents().contains(PollFlags::HUP)
                    {
                        drop(guard);
                        break;
                    }
                    if fds[0].revents().contains(PollFlags::IN) {
                        if let Err(err) = guard.read() {
                            match err {
                                wayland_backend::client::WaylandError::Io(io_err)
                                    if io_err.kind() == std::io::ErrorKind::WouldBlock => {}
                                _ => break,
                            }
                        }
                    } else {
                        drop(guard);
                        if !initial_globals_checked {
                            initial_globals_checked = true;
                            if state.manager.is_none() {
                                break;
                            }
                        }
                    }
                }
                Err(rustix::io::Errno::INTR) => {
                    drop(guard);
                }
                Err(_) => {
                    drop(guard);
                    break;
                }
            }
        }
        state.destroy_proxies();
        let _ = conn.flush();
    }

    pub fn subscription(handle: WaylandHandle) -> Subscription<TabletEvent> {
        Subscription::run_with(handle, |&handle| {
            iced::stream::channel(
                64,
                move |mut sender: mpsc::Sender<TabletEvent>| async move {
                    let Ok((stop_rd, stop_wr)) = rustix::pipe::pipe() else {
                        std::future::pending::<()>().await;
                        return;
                    };
                    let stop_file = unsafe {
                        use std::os::fd::IntoRawFd;
                        std::fs::File::from_raw_fd(stop_wr.into_raw_fd())
                    };
                    let (tx, mut rx) = mpsc::channel::<TabletEvent>(64);
                    let worker =
                        thread::Builder::new()
                            .name("wayland-tablet".into())
                            .spawn(move || {
                                let backend = unsafe {
                                    SysBackend::from_foreign_display(handle.display as *mut _)
                                };
                                let conn = Connection::from_backend(backend);
                                let mut tx = tx;
                                run_on_connection(
                                    conn,
                                    TargetSurface::ForeignPtr(handle.surface),
                                    stop_rd,
                                    |ev| tx.try_send(ev).is_ok() || !tx.is_closed(),
                                );
                            });

                    let Ok(worker) = worker else {
                        std::future::pending::<()>().await;
                        return;
                    };

                    struct ShutdownGuard {
                        stop_file: Option<std::fs::File>,
                        worker: Option<thread::JoinHandle<()>>,
                    }
                    impl Drop for ShutdownGuard {
                        fn drop(&mut self) {
                            if let Some(mut f) = self.stop_file.take() {
                                let _ = f.write_all(&[1]);
                            }
                            if let Some(handle) = self.worker.take() {
                                let _ = handle.join();
                            }
                        }
                    }

                    let _guard = ShutdownGuard {
                        stop_file: Some(stop_file),
                        worker: Some(worker),
                    };

                    use iced::futures::StreamExt;
                    while let Some(ev) = rx.next().await {
                        if sender.send(ev).await.is_err() {
                            break;
                        }
                    }
                },
            )
        })
    }
}
