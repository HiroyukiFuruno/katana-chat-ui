use super::*;
type TestResult<T = ()> = Result<T, Box<dyn std::error::Error>>;

fn run(future: impl std::future::Future<Output = TestResult>) -> TestResult {
    tokio::runtime::Builder::new_current_thread()
        .enable_all()
        .build()?
        .block_on(future)
}

#[test]
fn unrelated_event_cannot_mutate_configuration_state() -> TestResult {
    run(async {
        let state = SessionConfigState::default();
        let (events, mut received) = mpsc::channel(1);
        let error = state
            .publish(AcpTransportEvent::Closed, &events)
            .await
            .err()
            .ok_or("expected rejection")?;
        assert_eq!(
            error.data,
            Some(serde_json::Value::String(
                "expected a session configuration event".into()
            ))
        );
        assert!(received.try_recv().is_err());
        assert!(!state.contains("unit", "model")?);
        Ok(())
    })
}

fn poison(state: SessionConfigState) {
    assert!(
        std::thread::spawn(move || {
            if let Ok(_guard) = state.ids.lock() {
                /* WHY: Mutexのpoison後の契約を検証するため、保持中のunwindを注入する。 */
                std::panic::resume_unwind(Box::new("unit poison fixture"));
            }
        })
        .join()
        .is_err()
    );
}

#[test]
fn poisoned_state_reports_lookup_and_publication_failure() -> TestResult {
    let state = SessionConfigState::default();
    poison(state.clone());
    assert_eq!(
        state.contains("unit", "model"),
        Err("session configuration state poisoned".into())
    );
    run(async {
        let (events, _received) = mpsc::channel(1);
        let event = AcpTransportEvent::SessionConfigOptionsUpdated {
            session_id: "unit".into(),
            config_options: Vec::new(),
        };
        let error = state
            .publish(event, &events)
            .await
            .err()
            .ok_or("expected poison error")?;
        assert_eq!(
            error.data,
            Some(serde_json::Value::String(
                "session configuration state poisoned".into()
            ))
        );
        Ok(())
    })
}
