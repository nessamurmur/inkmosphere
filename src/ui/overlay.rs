use super::{
    App, GRAPHITE, Input, PAPER, Phase, TEAL, Trigger,
    desktop::{Panel, Voice},
};
use iced::{
    Alignment::Center,
    Border, Color, Element, Fill, Shadow, Vector, color,
    widget::{button, column, container, opaque, row, scrollable, space, stack, text, text_input},
};

const MUTED: Color = color!(0x656f73);
const EDGE: Color = color!(0xdee1db);
const PALE: Color = color!(0xf2f3ee);

fn key(label: &str) -> Element<'_, Input> {
    container(text(label).size(13).color(MUTED))
        .padding([2, 6])
        .style(|_| container::Style {
            background: Some(PAPER.into()),
            border: Border {
                width: 1.,
                radius: 5.into(),
                color: EDGE,
            },
            ..Default::default()
        })
        .into()
}

fn link(_: &iced::Theme, state: button::Status) -> button::Style {
    let hover = matches!(state, button::Status::Hovered | button::Status::Pressed);
    button::Style {
        background: hover.then_some(PALE.into()),
        text_color: if hover { TEAL } else { MUTED },
        border: Border::default().rounded(7),
        ..Default::default()
    }
}

fn action<'a>(keys: &'a str, what: &'a str) -> Element<'a, Input> {
    row![
        text(what).size(15).color(GRAPHITE),
        space::horizontal(),
        key(keys)
    ]
    .align_y(Center)
    .spacing(6)
    .into()
}

impl App {
    fn target(&self) -> &'static str {
        match &self.desktop.link {
            Some(link) if link.destination == super::Destination::Request => {
                "Send to requesting chat"
            }
            Some(_) => "Send to OpenCode",
            None => "Copy chat request",
        }
    }

    fn shortcuts(&self) -> Element<'_, Input> {
        let (near, far) = if self.desktop.swapped {
            ("Right", "Middle")
        } else {
            ("Middle", "Right")
        };
        let group = |title| text(title).size(14).color(TEAL);
        let drawing = column![
            group("On the paper"),
            action("Tip / drag", "Draw"),
            action("Shift + click", "Erase a stroke"),
            action("Ctrl + Z", "Undo"),
            action("Ctrl + Shift + Z", "Redo"),
            action("Scroll / pinch", "Zoom"),
            action("F", "Center all ink"),
            action("Home", "Reset view"),
            if !self.project_paper() {
                button(action("Ctrl + O", "Open or name a paper"))
                    .on_press(Input::Browse)
                    .padding(0)
                    .style(link)
                    .into()
            } else {
                action("Esc", "Cancel")
            },
        ]
        .spacing(11)
        .width(Fill);
        let sharing = column![
            group("With a chat"),
            action("R + drag", "Select area"),
            action("L + circle", "Mark a line"),
            action("Hold V", "Dictate privately"),
            action(
                "Shift + V",
                if self.desktop.link.is_some() {
                    "Talk and send"
                } else {
                    "Talk and copy"
                }
            ),
            action("Ctrl + Enter", self.target()),
            action("Ctrl + Shift + C", "Copy PNG"),
            action("Ctrl + K", "Keep preview"),
            action("Ctrl + Shift + V", "Copy voice note"),
        ]
        .spacing(11)
        .width(Fill);
        let controls: Element<Input> = if self.size[0] > 640. {
            row![drawing, sharing].spacing(36).into()
        } else {
            column![drawing, sharing].spacing(23).into()
        };
        let pen = container(
            column![
                row![
                    group("Wacom One"),
                    space::horizontal(),
                    button(text("Swap buttons").size(13))
                        .on_press(Input::SwapButtons)
                        .style(link)
                ]
                .align_y(Center),
                action(near, "Near button   ·   Hold and move to pan"),
                action(
                    far,
                    if self.desktop.link.is_some() {
                        "Far button   ·   Hold to talk, release to send"
                    } else {
                        "Far button   ·   Hold to talk, release to copy"
                    }
                ),
            ]
            .spacing(9),
        )
        .padding([14, 17])
        .width(Fill)
        .style(|_| container::Style {
            background: Some(PALE.into()),
            border: Border::default().rounded(12),
            ..Default::default()
        });
        let card = container(
            column![
                row![
                    text("Keyboard & pen").size(25).color(GRAPHITE),
                    space::horizontal(),
                    button(
                        row![text("Close").size(14), key("Esc")]
                            .align_y(Center)
                            .spacing(8)
                    )
                    .on_press(Input::Shortcuts)
                    .style(link)
                ]
                .align_y(Center),
                scrollable(
                    column![
                        controls,
                        pen,
                        text("Esc cancels. Release Shift before V to cancel a voice message.")
                            .size(14)
                            .color(MUTED),
                    ]
                    .padding(iced::Padding {
                        right: 18.,
                        ..iced::Padding::default()
                    })
                    .spacing(22)
                )
                .height(iced::Length::Shrink)
            ]
            .spacing(23),
        )
        .padding(27)
        .max_width(668)
        .max_height(self.size[1] - 44.);
        modal(card)
    }

    fn papers<'a>(
        &'a self,
        name: &'a str,
        titles: &'a [String],
        error: &'a str,
    ) -> Element<'a, Input> {
        let typed = Input::SelectPaper(name.to_owned());
        let field = text_input("Paper name", name)
            .id("paper-title")
            .padding(11)
            .on_input(Input::TypeName)
            .style(|theme, status| {
                let mut field = text_input::default(theme, status);
                field.background = Color::WHITE.into();
                field.border = Border {
                    radius: 8.into(),
                    width: 1.,
                    color: if matches!(status, text_input::Status::Focused { .. }) {
                        TEAL
                    } else {
                        EDGE
                    },
                };
                field
            })
            .on_submit(typed.clone());
        let open = button(text("Open").size(15).color(Color::WHITE))
            .padding([9, 20])
            .on_press(typed)
            .style(|_, _| button::Style {
                background: Some(TEAL.into()),
                border: Border::default().rounded(8),
                ..Default::default()
            });
        let mut list = column![
            button(text("Personal paper").color(TEAL).size(15))
                .on_press(Input::SelectPaper(String::new()))
                .style(link)
        ]
        .spacing(3);
        for title in titles {
            list = list.push(
                button(text(title).color(GRAPHITE).size(15))
                    .on_press(Input::SelectPaper(title.clone()))
                    .style(link),
            );
        }
        let mut panel = column![
            row![text("Open a paper").size(23).color(GRAPHITE), space::horizontal(), button(key("Esc")).style(link).on_press(Input::Shortcuts)].align_y(Center),
            text("A new name opens a blank paper. Save a copy to keep your current ink and its history under a new name.").size(14).color(MUTED),
            field,
            row![button(text("Save a copy").size(15)).on_press(Input::SaveCopy).style(link),space::horizontal(), open].align_y(Center)
        ].spacing(14);
        if !error.is_empty() {
            panel = panel.push(text(error).size(14).color(color!(0x9a3434)));
        }
        let content = panel.push(list);
        modal(
            container(scrollable(content.padding(10)).height(iced::Length::Shrink))
                .padding(15)
                .max_width(460)
                .max_height(self.size[1] - 44.),
        )
    }

    fn feedback(&self) -> Option<String> {
        let state = &self.desktop;
        let note = match &state.voice {
            Voice::Armed(_) => "Hold to talk",
            Voice::Recording(Trigger::Dictate, _) => {
                "Recording privately   ·   Release V to review   ·   Esc cancels"
            }
            Voice::Recording(..) if state.link.is_some() => {
                "Recording   ·   Release to send   ·   Esc cancels"
            }
            Voice::Recording(..) => {
                "Recording   ·   Release to copy a chat request   ·   Esc cancels"
            }
            Voice::Decoding(..) => "Transcribing on this device   ·   Esc cancels",
            Voice::Idle if self.sending() => "Sending to chat…",
            Voice::Idle if state.notice.is_some() => {
                return state.notice.as_ref().map(|(s, _)| s.clone());
            }
            Voice::Idle if !state.words.is_empty() => {
                return Some(format!("{}    ·    Ctrl+Enter to share", state.words));
            }
            Voice::Idle => match self.phase {
                Phase::Selecting => "Drag a box to share only that area   ·   Esc cancels",
                Phase::Lasso => "Circle one complete line   ·   Esc cancels",
                Phase::Writing {
                    needs_correction: true,
                    ..
                } => "Clarify the note   ·   Ctrl+Z removes a stroke",
                Phase::Writing { .. } => "Write in blue or hold V   ·   Ctrl+Enter to share",
                Phase::Waiting(..) => "Waiting for a preview   ·   Esc cancels",
                Phase::Preview(..) | Phase::InkPreview(_) => {
                    "Preview   ·   Ctrl+K to keep   ·   Esc to discard"
                }
                Phase::Published(_) => "Shared snapshot   ·   Esc withdraws access",
                _ if self.region.is_some() => "Only this area will be shared   ·   Esc clears",
                _ if state
                    .link
                    .as_ref()
                    .is_some_and(|link| link.destination == super::Destination::Request) =>
                {
                    "Chat is waiting   ·   Ctrl+Enter sends once   ·   Esc closes"
                }
                _ if state.link.is_some() => "OpenCode   ·   Ctrl+Enter to send",
                _ => return None,
            },
        };
        Some(note.to_owned())
    }

    pub fn view(&self) -> Element<'_, Input> {
        let mut layers = stack![self.canvas()];
        if let Some(name) = &self.desktop.title {
            layers = layers.push(container(text(name).size(15).color(MUTED)).padding([19, 24]));
        }
        match &self.desktop.panel {
            Panel::Canvas => {}
            Panel::Help => return layers.push(self.shortcuts()).into(),
            Panel::Papers {
                name,
                titles,
                error,
            } => return layers.push(self.papers(name, titles, error)).into(),
        }
        let hint = button(
            row![key("Shift"), key("H"), text("Shortcuts").size(13)]
                .align_y(Center)
                .spacing(4),
        )
        .style(link)
        .padding([5, 7])
        .on_press(Input::Shortcuts);
        let mut footer = row![].align_y(Center).spacing(16);
        if let Some(feedback) = self.feedback() {
            let tint = if matches!(self.desktop.voice, Voice::Recording(..)) {
                color!(0x9a3434)
            } else {
                TEAL
            };
            let status = container(text(feedback).size(14).color(tint))
                .padding([7, 12])
                .style(|_| container::Style {
                    background: Some(PALE.into()),
                    border: Border::default().rounded(9),
                    ..Default::default()
                });
            footer = footer.push(container(status).max_width(self.size[0] - 200.));
        }
        layers
            .push(
                container(footer.push(space::horizontal()).push(hint))
                    .padding([12, 15])
                    .align_bottom(Fill)
                    .width(Fill),
            )
            .into()
    }
}

fn modal(card: iced::widget::Container<'_, Input>) -> Element<'_, Input> {
    let card = card.style(|_| container::Style {
        background: Some(PAPER.into()),
        border: Border {
            radius: 18.into(),
            width: 1.,
            color: EDGE,
        },
        shadow: Shadow {
            color: color!(0x1f342e, 0.12),
            offset: Vector::new(0., 8.),
            blur_radius: 34.,
        },
        ..Default::default()
    });
    opaque(
        container(card)
            .center(Fill)
            .padding(20)
            .style(|_| container::Style {
                background: Some(color!(0x303e3a, 0.10).into()),
                ..Default::default()
            }),
    )
}
