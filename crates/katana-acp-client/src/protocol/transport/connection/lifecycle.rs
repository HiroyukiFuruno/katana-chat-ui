use super::TestResult;
use super::event_assertions::assert_session_events;
use super::{Settings, exchange, run_test};
use crate::protocol::AcpTransportEvent;

#[test]
fn initialized_session_projects_capabilities_config_and_close() -> TestResult {
    run_test(async {
        for configured in [false, true] {
            let (result, events) = exchange(Settings {
                fail_initialize: false,
                fail_session: false,
                configured,
            })
            .await?;
            result?;
            assert_session_events(&events, configured)?;
        }
        Ok(())
    })
}

#[test]
fn rejected_initialize_never_starts_session_and_session_error_preserves_initialize() -> TestResult {
    run_test(async {
        let (result, events) = exchange(Settings {
            fail_initialize: true,
            fail_session: false,
            configured: false,
        })
        .await?;
        assert!(result.is_err());
        assert!(events.is_empty());
        let (result, events) = exchange(Settings {
            fail_initialize: false,
            fail_session: true,
            configured: false,
        })
        .await?;
        assert!(result.is_err());
        assert!(matches!(
            events.as_slice(),
            [AcpTransportEvent::Initialized { .. }]
        ));
        Ok(())
    })
}
