use super::*;
use agent_client_protocol::v1::schema::SessionConfigSelectGroup;

#[test]
fn boolean_options_remain_non_model_without_invented_choices() {
    let options = project_config_options(vec![SessionConfigOption::boolean(
        "verbose", "Verbose", true,
    )]);
    assert_eq!(options[0].category, AcpSessionConfigCategory::Other);
    assert!(options[0].current_value.is_none());
    assert!(options[0].values.is_empty());
}

#[test]
fn grouped_choices_are_flattened_in_agent_order() {
    let groups = vec![
        SessionConfigSelectGroup::new(
            "first",
            "First",
            vec![SessionConfigSelectOption::new("a", "A")],
        ),
        SessionConfigSelectGroup::new(
            "second",
            "Second",
            vec![SessionConfigSelectOption::new("b", "B")],
        ),
    ];
    let options = project_config_options(vec![SessionConfigOption::select(
        "mode", "Mode", "b", groups,
    )]);
    assert_eq!(
        options[0]
            .values
            .iter()
            .map(|value| value.id.as_str())
            .collect::<Vec<_>>(),
        ["a", "b"]
    );
    assert_eq!(options[0].current_value.as_deref(), Some("b"));
    assert_eq!(options[0].category, AcpSessionConfigCategory::Other);
}
