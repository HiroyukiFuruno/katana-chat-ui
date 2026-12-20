use super::{AcpTransportEvent, TestResult};

#[test]
fn duplicate_initialization_is_not_a_session_start() {
    let initialized = || AcpTransportEvent::Initialized {
        protocol_version: "1".into(),
        image: true,
        embedded_context: true,
    };
    let events = [initialized(), initialized()];
    let error = assert_session_events(&events, false).err();
    assert_eq!(
        error.map(|e| e.to_string()).as_deref(),
        Some("missing session event")
    );
}

pub(super) fn assert_session_events(events: &[AcpTransportEvent], configured: bool) -> TestResult {
    assert!(
        matches!(&events[0], AcpTransportEvent::Initialized { protocol_version, image: true, embedded_context: true } if protocol_version == "1")
    );
    let AcpTransportEvent::SessionStarted {
        session_id,
        config_ids,
        config_options,
    } = &events[1]
    else {
        return Err("missing session event".into());
    };
    assert_eq!(session_id, "unit-session");
    assert_eq!(config_ids.len(), usize::from(configured));
    assert_eq!(config_options.len(), usize::from(configured));
    if configured {
        assert_eq!(config_options[0].current_value.as_deref(), Some("unit"));
    }
    assert_eq!(events.len(), 2);
    Ok(())
}
