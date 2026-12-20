use super::projection::{AFTER, BEFORE, DIFF, PATH, SOURCE, SUMMARY, kinds, surface};
use crate::{ChatUiAction, ChatUiActionMapper, OutputStatus};
use katana_ui_core::render_model::{UiHostActionPlan, UiNode};

const PREFIX: &str = "output.7";
const FIELDS: &[&[(&str, &str)]] = &[
    &[("heading", "Text"), ("body", SOURCE)],
    &[("heading", "Code"), ("language", "rust"), ("body", SOURCE)],
    &[
        ("heading", "File candidate"),
        ("path", PATH),
        ("mime-type", "text/plain"),
        ("body", SOURCE),
    ],
    &[
        ("heading", "Diff candidate"),
        ("summary", SUMMARY),
        ("path", PATH),
        ("body", DIFF),
        ("original.heading", "Before"),
        ("original", BEFORE),
        ("updated.heading", "After"),
        ("updated", AFTER),
    ],
    &[
        ("heading", "Tool result"),
        ("tool", "tool name"),
        ("body", SUMMARY),
    ],
    &[
        ("heading", "Permission request"),
        ("action-label", "Run command"),
        ("body", SUMMARY),
    ],
];

#[test]
fn all_output_kinds_keep_exact_sources_in_separate_nodes() -> Result<(), Box<dyn std::error::Error>>
{
    for (kind, expected) in kinds().into_iter().zip(FIELDS) {
        let surface = surface(kind, OutputStatus::Ready);
        let saved = serde_json::to_vec(&surface)?;
        let tree = super::super::output_node(&surface, PREFIX)?;
        assert_eq!(tree.id().as_str(), PREFIX);
        for (suffix, value) in *expected {
            let node = find(&tree, suffix)?;
            assert_eq!(&node.props().label, value);
            assert_eq!(
                node.props()
                    .text
                    .spans
                    .iter()
                    .map(|span| span.text.as_str())
                    .collect::<String>(),
                *value
            );
        }
        assert!(find(&tree, "heading")?.props().text.spans[0].style.bold);
        assert_eq!(serde_json::to_vec(&surface)?, saved);
    }
    Ok(())
}

#[test]
fn status_projection_keeps_exact_action_order_and_payload() -> Result<(), Box<dyn std::error::Error>>
{
    for status in statuses() {
        for kind in kinds() {
            let surface = surface(kind, status.clone());
            let tree = super::super::output_node(&surface, PREFIX)?;
            let plans = UiHostActionPlan::collect_from_root(&tree);
            assert_eq!(plans.len(), surface.actions.len());
            for (index, (plan, action)) in plans.iter().zip(&surface.actions).enumerate() {
                assert_eq!(plan.target.as_str(), format!("{PREFIX}.action.{index}"));
                assert_eq!(
                    ChatUiActionMapper::from_host_action(plan)?,
                    ChatUiAction::Output {
                        output_id: action.output_id,
                        kind: action.kind
                    }
                );
            }
        }
    }
    Ok(())
}

pub(super) fn find<'a>(
    tree: &'a UiNode,
    suffix: &str,
) -> Result<&'a UiNode, Box<dyn std::error::Error>> {
    let id = format!("{PREFIX}.{suffix}");
    tree.children()
        .iter()
        .find(|node| node.id().as_str() == id)
        .ok_or_else(|| format!("missing {id}").into())
}

#[test]
fn code_without_language_keeps_body_and_source_accessibility()
-> Result<(), Box<dyn std::error::Error>> {
    let surface = surface(
        crate::ChatOutputKind::Code(crate::CodeOutput::new(None, SOURCE)),
        OutputStatus::Ready,
    );
    let tree = super::super::output_node(&surface, PREFIX)?;
    assert_eq!(find(&tree, "body")?.props().label, SOURCE);
    assert_eq!(find(&tree, "body")?.props().accessibility_label, "Source");
    assert!(find(&tree, "language").is_err());
    Ok(())
}

fn statuses() -> [OutputStatus; 6] {
    [
        OutputStatus::Ready,
        OutputStatus::PendingHost,
        OutputStatus::Applied,
        OutputStatus::Reverted,
        OutputStatus::Rejected,
        OutputStatus::Failed("failure".into()),
    ]
}
