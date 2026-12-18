#![cfg(target_os = "linux")]

use digital_paper::{
    agent::Mode,
    paper::Point,
    sheet::Sheet,
    ui::{
        App, Input, SIZE, TabletEvent,
        tablet::{
            BTN_STYLUS, BTN_STYLUS2,
            wayland::{TargetSurface, run_on_connection},
        },
    },
};
use iced::{Event, Point as IcedPoint, Settings, mouse};
use iced_test::Simulator;
use std::{
    io::Write,
    os::fd::{FromRawFd, IntoRawFd},
    os::unix::net::UnixStream,
    sync::{Arc, mpsc},
    thread,
    time::Duration,
};
use wayland_client::{
    Connection, Dispatch as ClientDispatch, Proxy, QueueHandle as ClientQueueHandle,
    protocol::{
        wl_compositor::WlCompositor,
        wl_registry::{self as c_registry, WlRegistry},
        wl_surface::{self as c_surface, WlSurface as ClientSurface},
    },
};
use wayland_protocols::wp::tablet::zv2::server::{
    zwp_tablet_manager_v2::{self, ZwpTabletManagerV2},
    zwp_tablet_pad_group_v2::{self, ZwpTabletPadGroupV2},
    zwp_tablet_pad_ring_v2::{self, ZwpTabletPadRingV2},
    zwp_tablet_pad_strip_v2::{self, ZwpTabletPadStripV2},
    zwp_tablet_pad_v2::{self, ZwpTabletPadV2},
    zwp_tablet_seat_v2::{self, ZwpTabletSeatV2},
    zwp_tablet_tool_v2::{self, ZwpTabletToolV2},
    zwp_tablet_v2::{self, ZwpTabletV2},
};
use wayland_server::{
    Client, DataInit, Dispatch as ServerDispatch, Display, DisplayHandle, GlobalDispatch, New,
    backend::ClientData,
    protocol::{
        wl_compositor::{self, WlCompositor as ServerCompositor},
        wl_seat::{self, WlSeat as ServerSeat},
        wl_surface::{self, WlSurface as ServerSurface},
    },
};

struct NoopClientData;
impl ClientData for NoopClientData {}

struct MockCompositor {
    surfaces: Vec<ServerSurface>,
    tablet_seat: Option<ZwpTabletSeatV2>,
    tablet: Option<ZwpTabletV2>,
    pen: Option<ZwpTabletToolV2>,
    eraser: Option<ZwpTabletToolV2>,
}

impl MockCompositor {
    fn new() -> Self {
        Self {
            surfaces: Vec::new(),
            tablet_seat: None,
            tablet: None,
            pen: None,
            eraser: None,
        }
    }
}

impl GlobalDispatch<ServerCompositor, ()> for MockCompositor {
    fn bind(
        _: &mut Self,
        _: &DisplayHandle,
        _: &Client,
        resource: New<ServerCompositor>,
        _: &(),
        data_init: &mut DataInit<'_, Self>,
    ) {
        data_init.init(resource, ());
    }
}

impl ServerDispatch<ServerCompositor, ()> for MockCompositor {
    fn request(
        state: &mut Self,
        _: &Client,
        _: &ServerCompositor,
        request: wl_compositor::Request,
        _: &(),
        _: &DisplayHandle,
        data_init: &mut DataInit<'_, Self>,
    ) {
        if let wl_compositor::Request::CreateSurface { id } = request {
            let surface = data_init.init(id, ());
            state.surfaces.push(surface);
        }
    }
}

impl ServerDispatch<ServerSurface, ()> for MockCompositor {
    fn request(
        _: &mut Self,
        _: &Client,
        _: &ServerSurface,
        _: wl_surface::Request,
        _: &(),
        _: &DisplayHandle,
        _: &mut DataInit<'_, Self>,
    ) {
    }
}

impl GlobalDispatch<ServerSeat, ()> for MockCompositor {
    fn bind(
        _: &mut Self,
        _: &DisplayHandle,
        _: &Client,
        resource: New<ServerSeat>,
        _: &(),
        data_init: &mut DataInit<'_, Self>,
    ) {
        let seat = data_init.init(resource, ());
        seat.name("seat0".into());
    }
}

impl ServerDispatch<ServerSeat, ()> for MockCompositor {
    fn request(
        _: &mut Self,
        _: &Client,
        _: &ServerSeat,
        _: wl_seat::Request,
        _: &(),
        _: &DisplayHandle,
        _: &mut DataInit<'_, Self>,
    ) {
    }
}

impl GlobalDispatch<ZwpTabletManagerV2, ()> for MockCompositor {
    fn bind(
        _: &mut Self,
        _: &DisplayHandle,
        _: &Client,
        resource: New<ZwpTabletManagerV2>,
        _: &(),
        data_init: &mut DataInit<'_, Self>,
    ) {
        data_init.init(resource, ());
    }
}

impl ServerDispatch<ZwpTabletManagerV2, ()> for MockCompositor {
    fn request(
        state: &mut Self,
        client: &Client,
        _: &ZwpTabletManagerV2,
        request: zwp_tablet_manager_v2::Request,
        _: &(),
        dh: &DisplayHandle,
        data_init: &mut DataInit<'_, Self>,
    ) {
        if let zwp_tablet_manager_v2::Request::GetTabletSeat { tablet_seat, .. } = request {
            let seat = data_init.init(tablet_seat, ());
            let tablet = client
                .create_resource::<ZwpTabletV2, (), Self>(dh, 1, ())
                .unwrap();
            seat.tablet_added(&tablet);
            tablet.name("Wacom Intuos S Pen".into());
            tablet.id(0x056a, 0x037a);
            tablet.done();

            let pen = client
                .create_resource::<ZwpTabletToolV2, (), Self>(dh, 1, ())
                .unwrap();
            seat.tool_added(&pen);
            pen._type(zwp_tablet_tool_v2::Type::Pen);
            pen.hardware_id_wacom(0x056a, 0x037a);
            pen.capability(zwp_tablet_tool_v2::Capability::Tilt);
            pen.done();

            let eraser = client
                .create_resource::<ZwpTabletToolV2, (), Self>(dh, 1, ())
                .unwrap();
            seat.tool_added(&eraser);
            eraser._type(zwp_tablet_tool_v2::Type::Eraser);
            eraser.hardware_id_wacom(0x056a, 0x037a);
            eraser.done();

            // Announce a Wacom ExpressKeys pad with a mandatory pad group, ring, and strip.
            let pad = client
                .create_resource::<ZwpTabletPadV2, (), Self>(dh, 1, ())
                .unwrap();
            seat.pad_added(&pad);
            let group = client
                .create_resource::<ZwpTabletPadGroupV2, (), Self>(dh, 1, ())
                .unwrap();
            pad.group(&group);
            let ring = client
                .create_resource::<ZwpTabletPadRingV2, (), Self>(dh, 1, ())
                .unwrap();
            group.ring(&ring);
            let strip = client
                .create_resource::<ZwpTabletPadStripV2, (), Self>(dh, 1, ())
                .unwrap();
            group.strip(&strip);
            group.modes(1);
            group.done();
            pad.buttons(4);
            pad.done();

            state.tablet_seat = Some(seat);
            state.tablet = Some(tablet);
            state.pen = Some(pen);
            state.eraser = Some(eraser);
        }
    }
}

impl ServerDispatch<ZwpTabletSeatV2, ()> for MockCompositor {
    fn request(
        _: &mut Self,
        _: &Client,
        _: &ZwpTabletSeatV2,
        _: zwp_tablet_seat_v2::Request,
        _: &(),
        _: &DisplayHandle,
        _: &mut DataInit<'_, Self>,
    ) {
    }
}

impl ServerDispatch<ZwpTabletV2, ()> for MockCompositor {
    fn request(
        _: &mut Self,
        _: &Client,
        _: &ZwpTabletV2,
        _: zwp_tablet_v2::Request,
        _: &(),
        _: &DisplayHandle,
        _: &mut DataInit<'_, Self>,
    ) {
    }
}

impl ServerDispatch<ZwpTabletPadV2, ()> for MockCompositor {
    fn request(
        _: &mut Self,
        _: &Client,
        _: &ZwpTabletPadV2,
        _: zwp_tablet_pad_v2::Request,
        _: &(),
        _: &DisplayHandle,
        _: &mut DataInit<'_, Self>,
    ) {
    }
}

impl ServerDispatch<ZwpTabletPadGroupV2, ()> for MockCompositor {
    fn request(
        _: &mut Self,
        _: &Client,
        _: &ZwpTabletPadGroupV2,
        _: zwp_tablet_pad_group_v2::Request,
        _: &(),
        _: &DisplayHandle,
        _: &mut DataInit<'_, Self>,
    ) {
    }
}

impl ServerDispatch<ZwpTabletPadRingV2, ()> for MockCompositor {
    fn request(
        _: &mut Self,
        _: &Client,
        _: &ZwpTabletPadRingV2,
        _: zwp_tablet_pad_ring_v2::Request,
        _: &(),
        _: &DisplayHandle,
        _: &mut DataInit<'_, Self>,
    ) {
    }
}

impl ServerDispatch<ZwpTabletPadStripV2, ()> for MockCompositor {
    fn request(
        _: &mut Self,
        _: &Client,
        _: &ZwpTabletPadStripV2,
        _: zwp_tablet_pad_strip_v2::Request,
        _: &(),
        _: &DisplayHandle,
        _: &mut DataInit<'_, Self>,
    ) {
    }
}

impl ServerDispatch<ZwpTabletToolV2, ()> for MockCompositor {
    fn request(
        _: &mut Self,
        _: &Client,
        _: &ZwpTabletToolV2,
        _: zwp_tablet_tool_v2::Request,
        _: &(),
        _: &DisplayHandle,
        _: &mut DataInit<'_, Self>,
    ) {
    }
}

struct SurfaceSetup {
    compositor: Option<WlCompositor>,
}

impl ClientDispatch<WlRegistry, ()> for SurfaceSetup {
    fn event(
        state: &mut Self,
        registry: &WlRegistry,
        event: c_registry::Event,
        _: &(),
        _: &Connection,
        qh: &ClientQueueHandle<Self>,
    ) {
        if let c_registry::Event::Global {
            name,
            interface,
            version,
        } = event
            && interface == "wl_compositor"
        {
            state.compositor =
                Some(registry.bind::<WlCompositor, _, _>(name, version.min(4), qh, ()));
        }
    }
}

impl ClientDispatch<WlCompositor, ()> for SurfaceSetup {
    fn event(
        _: &mut Self,
        _: &WlCompositor,
        _: wayland_client::protocol::wl_compositor::Event,
        _: &(),
        _: &Connection,
        _: &ClientQueueHandle<Self>,
    ) {
    }
}

impl ClientDispatch<ClientSurface, ()> for SurfaceSetup {
    fn event(
        _: &mut Self,
        _: &ClientSurface,
        _: c_surface::Event,
        _: &(),
        _: &Connection,
        _: &ClientQueueHandle<Self>,
    ) {
    }
}

struct WacomHarness {
    display: Display<MockCompositor>,
    compositor: MockCompositor,
    events: mpsc::Receiver<TabletEvent>,
    stop_file: Option<std::fs::File>,
    worker: Option<thread::JoinHandle<()>>,
    _surfaces: Vec<ClientSurface>,
}

impl WacomHarness {
    fn start() -> Self {
        let mut display: Display<MockCompositor> = Display::new().unwrap();
        let mut dh = display.handle();
        dh.create_global::<MockCompositor, ServerCompositor, ()>(4, ());
        dh.create_global::<MockCompositor, ServerSeat, ()>(1, ());
        dh.create_global::<MockCompositor, ZwpTabletManagerV2, ()>(1, ());

        let (server_sock, client_sock) = UnixStream::pair().unwrap();
        dh.insert_client(server_sock, Arc::new(NoopClientData))
            .unwrap();

        let conn = Connection::from_socket(client_sock).unwrap();
        let mut setup_q = conn.new_event_queue::<SurfaceSetup>();
        let qh = setup_q.handle();
        let _reg = conn.display().get_registry(&qh, ());
        conn.flush().unwrap();

        let mut compositor = MockCompositor::new();
        let mut setup = SurfaceSetup { compositor: None };
        for _ in 0..50 {
            display.dispatch_clients(&mut compositor).unwrap();
            display.flush_clients().unwrap();
            if let Some(guard) = setup_q.prepare_read() {
                let _ = guard.read();
            }
            setup_q.dispatch_pending(&mut setup).unwrap();
            if setup.compositor.is_some() {
                break;
            }
            thread::sleep(Duration::from_millis(2));
        }
        let wl_comp = setup.compositor.expect("compositor global bound");
        let main_surface = wl_comp.create_surface(&qh, ());
        let other_surface = wl_comp.create_surface(&qh, ());
        conn.flush().unwrap();
        for _ in 0..10 {
            display.dispatch_clients(&mut compositor).unwrap();
            display.flush_clients().unwrap();
            if compositor.surfaces.len() >= 2 {
                break;
            }
            thread::sleep(Duration::from_millis(5));
        }
        assert_eq!(compositor.surfaces.len(), 2);

        let target = TargetSurface::ObjectId(main_surface.id());
        let (stop_rd, stop_wr) = rustix::pipe::pipe().unwrap();
        let stop_file = unsafe { std::fs::File::from_raw_fd(stop_wr.into_raw_fd()) };
        let (tx, rx) = mpsc::channel();
        let worker = thread::spawn(move || {
            run_on_connection(conn, target, stop_rd, |ev| tx.send(ev).is_ok());
        });

        for _ in 0..100 {
            display.dispatch_clients(&mut compositor).unwrap();
            display.flush_clients().unwrap();
            if compositor.pen.is_some() {
                break;
            }
            thread::sleep(Duration::from_millis(5));
        }
        assert!(
            compositor.pen.is_some(),
            "client must bind zwp_tablet_manager_v2 and receive Wacom pen tool"
        );

        Self {
            display,
            compositor,
            events: rx,
            stop_file: Some(stop_file),
            worker: Some(worker),
            _surfaces: vec![main_surface, other_surface],
        }
    }

    fn flush(&mut self) {
        self.display.dispatch_clients(&mut self.compositor).unwrap();
        self.display.flush_clients().unwrap();
    }

    fn recv(&mut self) -> TabletEvent {
        self.flush();
        self.events
            .recv_timeout(Duration::from_secs(2))
            .expect("expected TabletEvent from Wayland zwp_tablet_v2")
    }

    fn drain_into(&mut self, app: &mut App, expected: usize) -> Vec<TabletEvent> {
        let mut received = Vec::with_capacity(expected);
        for _ in 0..expected {
            let ev = self.recv();
            let _ = app.handle(Input::Tablet(ev));
            received.push(ev);
        }
        received
    }

    fn assert_no_more_events(&mut self) {
        self.flush();
        assert!(
            self.events.recv_timeout(Duration::from_millis(50)).is_err(),
            "unexpected extra TabletEvent"
        );
    }

    fn main_surface(&self) -> ServerSurface {
        self.compositor.surfaces[0].clone()
    }

    fn other_surface(&self) -> ServerSurface {
        self.compositor.surfaces[1].clone()
    }

    fn tablet(&self) -> ZwpTabletV2 {
        self.compositor.tablet.clone().unwrap()
    }

    fn pen(&self) -> ZwpTabletToolV2 {
        self.compositor.pen.clone().unwrap()
    }

    fn eraser(&self) -> ZwpTabletToolV2 {
        self.compositor.eraser.clone().unwrap()
    }
}

impl Drop for WacomHarness {
    fn drop(&mut self) {
        if let Some(mut f) = self.stop_file.take() {
            let _ = f.write_all(&[1]);
        }
        if let Some(worker) = self.worker.take() {
            let _ = worker.join();
        }
    }
}

fn mouse_stroke(app: &mut App, points: &[IcedPoint]) {
    let mut sim = Simulator::with_size(Settings::default(), SIZE, app.canvas());
    sim.point_at(points[0]);
    sim.simulate([Event::Mouse(mouse::Event::ButtonPressed(
        mouse::Button::Left,
    ))]);
    for &position in &points[1..] {
        sim.point_at(position);
        sim.simulate([Event::Mouse(mouse::Event::CursorMoved { position })]);
    }
    sim.simulate([Event::Mouse(mouse::Event::ButtonReleased(
        mouse::Button::Left,
    ))]);
    for m in sim.into_messages().collect::<Vec<_>>() {
        let _ = app.handle(m);
    }
}

#[test]
fn wacom_pen_tip_draws_stroke_over_wayland_tablet_v2() {
    let temp = tempfile::tempdir().unwrap();
    let path = temp.path().join("wacom.paper");
    let mut app = App::open(&path, Mode::Chat).unwrap();
    let mut harness = WacomHarness::start();
    let pen = harness.pen();
    let tablet = harness.tablet();
    let surface = harness.main_surface();

    // 1. Hovering in proximity must NOT draw.
    pen.proximity_in(1, &tablet, &surface);
    pen.motion(120.0, 140.0);
    pen.frame(1000);
    harness.drain_into(&mut app, 2); // ProximityIn + Hover

    // 2. Tip touches down with pressure and tilt, drags, then lifts.
    pen.down(2);
    pen.pressure(18_000);
    pen.tilt(12.0, -4.0);
    pen.frame(1005);
    pen.motion(170.0, 155.0);
    pen.pressure(36_000);
    pen.frame(1010);
    pen.motion(235.0, 195.0);
    pen.pressure(44_000);
    pen.frame(1015);
    pen.up();
    pen.frame(1020);
    pen.proximity_out();
    pen.frame(1025);
    harness.drain_into(&mut app, 5); // TipDown, TipMove, TipMove, TipUp, ProximityOut
    harness.assert_no_more_events();

    drop(app);
    let saved = Sheet::open(&path).unwrap();
    let strokes: Vec<_> = saved.paper().strokes().collect();
    assert_eq!(strokes.len(), 1);
    assert_eq!(
        strokes[0].1,
        &[Point(120, 140), Point(170, 155), Point(235, 195)]
    );
}

#[test]
fn wacom_fast_tap_same_frame_proximity_in_and_down_draws_dot() {
    let temp = tempfile::tempdir().unwrap();
    let path = temp.path().join("tap.paper");
    let mut app = App::open(&path, Mode::Chat).unwrap();
    let mut harness = WacomHarness::start();
    let pen = harness.pen();
    let tablet = harness.tablet();
    let surface = harness.main_surface();

    // Real Wacom hardware can emit proximity_in + motion + down in a single frame.
    pen.proximity_in(10, &tablet, &surface);
    pen.motion(300.0, 220.0);
    pen.down(11);
    pen.pressure(25_000);
    pen.frame(2000);
    pen.up();
    pen.proximity_out();
    pen.frame(2010);
    harness.drain_into(&mut app, 4); // ProximityIn, TipDown, TipUp, ProximityOut
    harness.assert_no_more_events();

    drop(app);
    let saved = Sheet::open(&path).unwrap();
    let strokes: Vec<_> = saved.paper().strokes().collect();
    assert_eq!(strokes.len(), 1);
    assert_eq!(strokes[0].1, &[Point(300, 220)]);
}

#[test]
fn wacom_eraser_tool_erases_existing_stroke_without_drawing() {
    let temp = tempfile::tempdir().unwrap();
    let path = temp.path().join("eraser.paper");
    let mut app = App::open(&path, Mode::Chat).unwrap();
    let mut harness = WacomHarness::start();
    let pen = harness.pen();
    let eraser = harness.eraser();
    let tablet = harness.tablet();
    let surface = harness.main_surface();

    // Draw one stroke with the pen tip.
    pen.proximity_in(1, &tablet, &surface);
    pen.motion(150.0, 200.0);
    pen.down(2);
    pen.frame(100);
    pen.motion(260.0, 200.0);
    pen.up();
    pen.proximity_out();
    pen.frame(110);
    harness.drain_into(&mut app, 4);

    // Flip pen over to the Wacom eraser end and tap the stroke.
    eraser.proximity_in(3, &tablet, &surface);
    eraser.motion(200.0, 200.0);
    eraser.down(4);
    eraser.frame(200);
    eraser.up();
    eraser.proximity_out();
    eraser.frame(210);
    harness.drain_into(&mut app, 4);
    harness.assert_no_more_events();

    drop(app);
    let saved = Sheet::open(&path).unwrap();
    assert_eq!(saved.paper().strokes().count(), 0);
}

#[test]
fn wacom_barrel_buttons_pan_and_trigger_voice_while_hovering() {
    let temp = tempfile::tempdir().unwrap();
    let path = temp.path().join("barrel.paper");
    let mut app = App::open(&path, Mode::Chat).unwrap();
    let mut harness = WacomHarness::start();
    let pen = harness.pen();
    let tablet = harness.tablet();
    let surface = harness.main_surface();

    pen.proximity_in(1, &tablet, &surface);
    pen.motion(300.0, 200.0);
    pen.frame(300);
    // Hold near barrel button (BTN_STYLUS) while hovering and move to pan.
    pen.button(2, BTN_STYLUS, zwp_tablet_tool_v2::ButtonState::Pressed);
    pen.frame(305);
    pen.motion(340.0, 225.0);
    pen.frame(310);
    pen.button(3, BTN_STYLUS, zwp_tablet_tool_v2::ButtonState::Released);
    pen.frame(315);
    // Press far barrel button (BTN_STYLUS2) to arm voice, then release.
    pen.button(4, BTN_STYLUS2, zwp_tablet_tool_v2::ButtonState::Pressed);
    pen.frame(320);
    pen.button(5, BTN_STYLUS2, zwp_tablet_tool_v2::ButtonState::Released);
    pen.frame(324);
    pen.proximity_out();
    pen.frame(325);
    harness.drain_into(&mut app, 8);
    harness.assert_no_more_events();

    // Draw a stroke at screen (340, 225): because we panned by (+40, +25),
    // the world coordinate should be shifted by (-40, -25) -> (300, 200)!
    pen.proximity_in(6, &tablet, &surface);
    pen.motion(340.0, 225.0);
    pen.down(7);
    pen.frame(400);
    pen.up();
    pen.proximity_out();
    pen.frame(410);
    harness.drain_into(&mut app, 4);

    drop(app);
    let saved = Sheet::open(&path).unwrap();
    let strokes: Vec<_> = saved.paper().strokes().collect();
    assert_eq!(strokes.len(), 1);
    assert_eq!(strokes[0].1, &[Point(300, 200)]);
}

#[test]
fn wacom_events_on_other_surface_are_ignored() {
    let temp = tempfile::tempdir().unwrap();
    let path = temp.path().join("other-surface.paper");
    let app = App::open(&path, Mode::Chat).unwrap();
    let mut harness = WacomHarness::start();
    let pen = harness.pen();
    let tablet = harness.tablet();
    let other = harness.other_surface();

    pen.proximity_in(1, &tablet, &other);
    pen.motion(100.0, 100.0);
    pen.down(2);
    pen.frame(500);
    pen.motion(200.0, 200.0);
    pen.up();
    pen.proximity_out();
    pen.frame(510);
    harness.assert_no_more_events();

    drop(app);
    let saved = Sheet::open(&path).unwrap();
    assert_eq!(saved.paper().strokes().count(), 0);
}

#[test]
fn mouse_still_works_alongside_wacom_and_emulated_pointer_never_doubles() {
    let temp = tempfile::tempdir().unwrap();
    let path = temp.path().join("both.paper");
    let mut app = App::open(&path, Mode::Chat).unwrap();
    let mut harness = WacomHarness::start();
    let pen = harness.pen();
    let tablet = harness.tablet();
    let surface = harness.main_surface();

    // 1. Mouse draws a stroke.
    mouse_stroke(
        &mut app,
        &[IcedPoint::new(50., 60.), IcedPoint::new(110., 60.)],
    );

    // 2. Wacom pen enters proximity and draws while a compositor also emits
    // an emulated wl_pointer left click; the mouse path must not double-draw.
    pen.proximity_in(1, &tablet, &surface);
    pen.motion(200.0, 120.0);
    pen.down(2);
    pen.frame(600);
    harness.drain_into(&mut app, 2);

    mouse_stroke(
        &mut app,
        &[IcedPoint::new(200., 120.), IcedPoint::new(260., 140.)],
    );

    pen.motion(260.0, 140.0);
    pen.up();
    pen.proximity_out();
    pen.frame(610);
    harness.drain_into(&mut app, 2);

    // 3. After proximity_out, mouse drawing works again.
    mouse_stroke(
        &mut app,
        &[IcedPoint::new(80., 300.), IcedPoint::new(180., 300.)],
    );

    drop(app);
    let saved = Sheet::open(&path).unwrap();
    assert_eq!(saved.paper().strokes().count(), 3);
}

#[test]
fn wacom_pen_tip_works_on_foreign_wayland_display_like_winit() {
    use wayland_backend::sys::client::Backend as SysBackend;
    use wayland_client::Proxy;

    let mut display: Display<MockCompositor> = Display::new().unwrap();
    let mut dh = display.handle();
    dh.create_global::<MockCompositor, ServerCompositor, ()>(4, ());
    dh.create_global::<MockCompositor, ServerSeat, ()>(1, ());
    dh.create_global::<MockCompositor, ZwpTabletManagerV2, ()>(1, ());

    let (server_sock, client_sock) = UnixStream::pair().unwrap();
    dh.insert_client(server_sock, Arc::new(NoopClientData))
        .unwrap();

    // Primary connection simulates winit owning wl_display and creating wl_surface.
    let winit_conn = Connection::from_socket(client_sock).unwrap();
    let mut setup_q = winit_conn.new_event_queue::<SurfaceSetup>();
    let qh = setup_q.handle();
    let _reg = winit_conn.display().get_registry(&qh, ());
    winit_conn.flush().unwrap();

    let mut compositor = MockCompositor::new();
    let mut setup = SurfaceSetup { compositor: None };
    for _ in 0..50 {
        display.dispatch_clients(&mut compositor).unwrap();
        display.flush_clients().unwrap();
        if let Some(guard) = setup_q.prepare_read() {
            let _ = guard.read();
        }
        setup_q.dispatch_pending(&mut setup).unwrap();
        if setup.compositor.is_some() {
            break;
        }
        thread::sleep(Duration::from_millis(2));
    }
    let main_surface = setup.compositor.unwrap().create_surface(&qh, ());
    winit_conn.flush().unwrap();
    for _ in 0..50 {
        display.dispatch_clients(&mut compositor).unwrap();
        display.flush_clients().unwrap();
        if !compositor.surfaces.is_empty() {
            break;
        }
        thread::sleep(Duration::from_millis(2));
    }

    // Attach our tablet listener via raw foreign wl_display* and wl_surface* pointers,
    // exercising the exact production path used by iced::window::run().
    let display_ptr = winit_conn.backend().display_ptr() as usize;
    let surface_ptr = main_surface.id().as_ptr() as usize;
    assert_ne!(display_ptr, 0);
    assert_ne!(surface_ptr, 0);

    let (stop_rd, stop_wr) = rustix::pipe::pipe().unwrap();
    let mut stop_file = unsafe { std::fs::File::from_raw_fd(stop_wr.into_raw_fd()) };
    let (tx, rx) = mpsc::channel();
    let worker = thread::spawn(move || {
        let backend = unsafe { SysBackend::from_foreign_display(display_ptr as *mut _) };
        let conn = Connection::from_backend(backend);
        run_on_connection(
            conn,
            TargetSurface::ForeignPtr(surface_ptr),
            stop_rd,
            |ev| tx.send(ev).is_ok(),
        );
    });

    for _ in 0..100 {
        display.dispatch_clients(&mut compositor).unwrap();
        display.flush_clients().unwrap();
        if compositor.pen.is_some() {
            break;
        }
        thread::sleep(Duration::from_millis(5));
    }
    let pen = compositor.pen.clone().unwrap();
    let tablet = compositor.tablet.clone().unwrap();
    let surface = compositor.surfaces[0].clone();

    pen.proximity_in(1, &tablet, &surface);
    pen.motion(90.0, 110.0);
    pen.down(2);
    pen.frame(100);
    pen.motion(190.0, 210.0);
    pen.up();
    pen.proximity_out();
    pen.frame(120);
    display.dispatch_clients(&mut compositor).unwrap();
    display.flush_clients().unwrap();

    let temp = tempfile::tempdir().unwrap();
    let path = temp.path().join("foreign.paper");
    let mut app = App::open(&path, Mode::Chat).unwrap();
    for _ in 0..4 {
        let ev = rx
            .recv_timeout(Duration::from_secs(2))
            .expect("expected TabletEvent on foreign wl_display");
        let _ = app.handle(Input::Tablet(ev));
    }

    let _ = stop_file.write_all(&[1]);
    worker.join().unwrap();

    drop(app);
    let saved = Sheet::open(&path).unwrap();
    let strokes: Vec<_> = saved.paper().strokes().collect();
    assert_eq!(strokes.len(), 1);
    assert_eq!(strokes[0].1, &[Point(90, 110), Point(190, 210)]);
}

#[test]
fn opening_help_while_pen_hovers_never_locks_out_mouse_after_returning() {
    let temp = tempfile::tempdir().unwrap();
    let path = temp.path().join("help-mouse.paper");
    let mut app = App::open(&path, Mode::Chat).unwrap();
    let mut harness = WacomHarness::start();
    let pen = harness.pen();
    let tablet = harness.tablet();
    let surface = harness.main_surface();

    // Pen enters proximity while on Canvas.
    pen.proximity_in(1, &tablet, &surface);
    pen.motion(200.0, 200.0);
    pen.frame(100);
    harness.drain_into(&mut app, 2);

    // User opens Shortcuts (Help) overlay; pen leaves range while Help is open.
    let _ = app.handle(Input::Shortcuts);
    pen.proximity_out();
    pen.frame(110);
    harness.drain_into(&mut app, 1);

    // User closes Help and draws with a mouse; mouse input must still work.
    let _ = app.handle(Input::Shortcuts);
    mouse_stroke(
        &mut app,
        &[IcedPoint::new(100., 120.), IcedPoint::new(220., 120.)],
    );

    drop(app);
    let saved = Sheet::open(&path).unwrap();
    assert_eq!(saved.paper().strokes().count(), 1);
}

#[test]
fn escape_during_pen_stroke_cancels_stroke_without_clearing_share_crop() {
    use digital_paper::{document::Document, ui::Message};

    let temp = tempfile::tempdir().unwrap();
    let path = temp.path().join("crop-escape.paper");
    let mut app = App::open(&path, Mode::Chat).unwrap();
    let mut harness = WacomHarness::start();
    let pen = harness.pen();
    let tablet = harness.tablet();
    let surface = harness.main_surface();

    // Draw two strokes, then select a region around only the first stroke.
    app.update(Message::Stroke(vec![Point(40, 60), Point(80, 60)]));
    app.update(Message::Stroke(vec![Point(40, 220), Point(80, 220)]));
    app.update(Message::SelectRegion);
    app.update(Message::Stroke(vec![Point(10, 10), Point(100, 100)]));
    assert!(app.has_region());

    // Start a new pen stroke and press Escape before lifting the tip.
    pen.proximity_in(1, &tablet, &surface);
    pen.motion(150.0, 150.0);
    pen.down(2);
    pen.frame(100);
    pen.motion(200.0, 180.0);
    pen.frame(110);
    harness.drain_into(&mut app, 3); // ProximityIn, TipDown, TipMove

    let _ = app.handle(Input::Paper(Message::Cancel));

    // Lifting after Escape must not commit the canceled stroke, and the crop stays intact.
    pen.up();
    pen.proximity_out();
    pen.frame(120);
    harness.drain_into(&mut app, 2);
    assert!(app.has_region());

    drop(app);
    let saved = Sheet::open(&path).unwrap();
    assert_eq!(
        Document::capture(saved.paper(), None)
            .unwrap()
            .strokes
            .len(),
        2
    );
}

#[test]
fn proximity_out_with_synthetic_button_release_interrupts_voice_instead_of_releasing() {
    use digital_paper::ui::{Message, Trigger, tablet::TabletState};
    use inkmosphere_core::interaction::Camera;

    let mut harness = WacomHarness::start();
    let pen = harness.pen();
    let tablet = harness.tablet();
    let surface = harness.main_surface();

    pen.proximity_in(1, &tablet, &surface);
    pen.motion(250.0, 200.0);
    pen.frame(100);
    pen.button(2, BTN_STYLUS2, zwp_tablet_tool_v2::ButtonState::Pressed);
    pen.frame(105);
    // Compositor emits synthetic button release + proximity_out in the same frame.
    pen.button(3, BTN_STYLUS2, zwp_tablet_tool_v2::ButtonState::Released);
    pen.proximity_out();
    pen.frame(110);

    let mut state = TabletState::default();
    let camera = Camera::default();
    let mut emitted = Vec::new();
    for _ in 0..4 {
        let ev = harness.recv();
        emitted.extend(state.apply(
            ev,
            &camera,
            mouse::Button::Middle,
            [SIZE.width, SIZE.height],
        ));
    }
    harness.assert_no_more_events();

    assert!(
        matches!(
            emitted.as_slice(),
            [Input::Press(Trigger::Pen), Input::Interrupt]
        ),
        "expected [Press(Pen), Interrupt], got {emitted:?}"
    );
    let _ = Message::Cancel;
}
