use super::{
    DRAFT, PROVIDER, helpers, residual_fixtures as f,
    residual_helpers::{self as h, SHORT, TestResult},
};
use katana_chat_ui::kuc::{ChatUiRuntime, ChatUiRuntimeFrame};
use katana_chat_ui::{ChatUiAction, ChatUiActionMapper, ChatUiSurface};

const MAX_FIXTURE_CONTENT_HEIGHT: u32 = 2_048;
const MAX_SCAN_STEPS: u32 = 64;
const SCAN_STEP: i32 = 40;
const ACTION_TARGET_HEIGHT: usize = 44;
const PERMISSION_TARGET_HEIGHT: usize = 20;

#[test]
fn short_flow_modes_keep_raw_input_and_typed_actions_in_one_public_target() -> TestResult {
    let mut source = f::thinking()?;
    source.vendor_bar = helpers::surface().vendor_bar;
    source.composer.text = DRAFT.into();
    let mut runtime = ChatUiRuntime::light(&source)?;
    input_reachable(&mut runtime, &source, "chat.thread")?;
    history_case(&mut runtime, &mut source)?;
    permission_case(&mut runtime, &mut source)?;
    menu_case(&mut runtime, &source)?;
    input_reachable(&mut runtime, &source, "chat.thread")?;
    Ok(())
}

fn history_case(runtime: &mut ChatUiRuntime, source: &mut ChatUiSurface) -> TestResult {
    source.history_panel = f::history()?.history_panel;
    source.history_panel.sessions.truncate(1);
    input_reachable(runtime, source, "chat.history")?;
    typed(
        runtime,
        source,
        ChatUiAction::SelectHistory {
            session_id: source.history_panel.sessions[0].session_id.clone(),
        },
    )?;
    source.history_panel.visible = false;
    Ok(())
}

fn permission_case(runtime: &mut ChatUiRuntime, source: &mut ChatUiSurface) -> TestResult {
    source.vendor_bar.permission_request = Some(f::permission());
    input_reachable(runtime, source, "chat.permission")?;
    typed(
        runtime,
        source,
        ChatUiAction::RespondPermission {
            request_id: 7,
            option_id: Some("allow/raw".into()),
        },
    )?;
    source.vendor_bar.permission_request = None;
    Ok(())
}

fn menu_case(runtime: &mut ChatUiRuntime, source: &ChatUiSurface) -> TestResult {
    let initial = runtime.render(source, SHORT)?;
    h::wheel(runtime, &initial, (0.0, 0.0), -100_000)?;
    let header = runtime.render(source, SHORT)?;
    helpers::press(runtime, &header, PROVIDER)?;
    input_reachable(runtime, source, "chat.dropdown.menu")?;
    typed(
        runtime,
        source,
        ChatUiAction::SelectVendor {
            vendor_id: source.vendor_bar.vendor_options[0].id.clone(),
        },
    )
}

fn input_reachable(runtime: &mut ChatUiRuntime, source: &ChatUiSurface, id: &str) -> TestResult {
    let frame = runtime.render(source, SHORT)?;
    assert!(h::node(frame.tree.root(), id).is_some());
    let height = h::scroll(&frame)?.content_height;
    let steps = scan_steps(height);
    assert_raw(source, &frame);
    h::clipped(&frame);
    h::wheel(runtime, &frame, (0.0, 0.0), 100_000)?;
    let bottom = runtime.render(source, SHORT)?;
    assert_raw(source, &bottom);
    assert_eq!(bottom.composer.bounds.height, 88);
    assert!(bottom.composer.bounds.y >= 0);
    assert!(bottom.composer.bounds.y.saturating_add_unsigned(88) <= SHORT.height as i32);
    h::clipped(&bottom);
    eprintln!(
        "short-flow mode={id} height={height} planned={steps} input={:?}",
        bottom.composer.bounds
    );
    Ok(())
}

fn typed(
    runtime: &mut ChatUiRuntime,
    source: &ChatUiSurface,
    expected: ChatUiAction,
) -> TestResult {
    let first = runtime.render(source, SHORT)?;
    let height = h::scroll(&first)?.content_height;
    let steps = scan_steps(height);
    h::wheel(runtime, &first, (0.0, 0.0), -100_000)?;
    for attempt in 0..steps {
        let frame = runtime.render(source, SHORT)?;
        assert_raw(source, &frame);
        h::clipped(&frame);
        trace_scan(&frame, &expected, attempt, height, steps)?;
        if full_action(&frame, &expected) {
            eprintln!(
                "short-flow {expected:?}: height={height}, planned={steps}, scans={}, budget={MAX_SCAN_STEPS}",
                attempt + 1,
            );
            return h::action(runtime, &frame, expected);
        }
        h::wheel(runtime, &frame, (0.0, 0.0), SCAN_STEP)?;
    }
    Err(format!(
        "unreachable short-flow action at height {height} within {steps}/{MAX_SCAN_STEPS} scans: {expected:?}"
    )
    .into())
}

fn trace_scan(
    frame: &ChatUiRuntimeFrame,
    expected: &ChatUiAction,
    attempt: u32,
    height: u32,
    steps: u32,
) -> TestResult {
    let offset = h::scroll(frame)?.offset_y;
    let rects = frame
        .action_hits
        .iter()
        .filter(|hit| {
            ChatUiActionMapper::from_host_action(&hit.action)
                .is_ok_and(|action| &action == expected)
        })
        .map(|hit| (hit.rect.x, hit.rect.y, hit.rect.width, hit.rect.height))
        .collect::<Vec<_>>();
    eprintln!(
        "scan action={expected:?} height={height} step={}/{steps} offset={offset} hits={rects:?}",
        attempt + 1
    );
    Ok(())
}

fn scan_steps(height: u32) -> u32 {
    assert!(
        height <= MAX_FIXTURE_CONTENT_HEIGHT,
        "small fixture exceeded independent height budget: {height}/{MAX_FIXTURE_CONTENT_HEIGHT}",
    );
    let steps = height / SCAN_STEP as u32 + 2;
    assert!(
        steps <= MAX_SCAN_STEPS,
        "fixture scan estimate exceeded budget: {steps}/{MAX_SCAN_STEPS}"
    );
    steps
}

fn full_action(frame: &ChatUiRuntimeFrame, expected: &ChatUiAction) -> bool {
    frame.action_hits.iter().any(|hit| {
        ChatUiActionMapper::from_host_action(&hit.action).is_ok_and(|actual| &actual == expected)
            && match expected {
                ChatUiAction::RespondPermission { .. } => {
                    hit.rect.height == PERMISSION_TARGET_HEIGHT
                }
                _ => hit.rect.height >= ACTION_TARGET_HEIGHT,
            }
    })
}

fn assert_raw(source: &ChatUiSurface, frame: &ChatUiRuntimeFrame) {
    assert_eq!(source.message_list.messages[0].body, "visible body");
    assert_eq!(source.composer.text, DRAFT);
    assert_eq!(frame.composer.layout.text(), DRAFT);
}
