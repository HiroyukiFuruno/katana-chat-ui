#[path = "prompt_tests.rs"]
mod prompt;
#[path = "wire_tests.rs"]
mod wire;
#[path = "worker_tests.rs"]
mod worker;

type TestResult<T = ()> = Result<T, Box<dyn std::error::Error>>;

use std::future::{Future, pending};
use std::time::Duration;

fn run_async(future: impl Future<Output = TestResult>) -> TestResult {
    tokio::runtime::Builder::new_current_thread()
        .enable_all()
        .build()?
        .block_on(future)
}

use agent_client_protocol::v1::schema::{
    CancelNotification, SetSessionConfigOptionRequest, SetSessionConfigOptionResponse,
};
use agent_client_protocol::v1::{ConnectionTo, Responder};
use agent_client_protocol::{Agent, Channel, Client};
use std::sync::{
    Arc,
    atomic::{AtomicUsize, Ordering},
};

use crate::protocol::{AcpSessionConfig, AcpSessionConfigCategory, AcpTransportEvent};

#[path = "tests/config_tests.rs"]
mod config_tests;
#[path = "tests/model_tests.rs"]
mod model_tests;

const CONFIG_EVENT_BUFFER: usize = 4;
use config_tests::{assert_rejected, seeded};
use model_tests::{
    confirmed_model_config, confirmed_model_response, confirmed_model_response_for,
    legacy_model_config,
};

#[path = "wire_peer.rs"]
mod wire_peer;
