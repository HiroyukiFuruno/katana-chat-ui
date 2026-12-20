use crate::{AiIntent, AiRequest, DocumentContext};
use std::{
    io::{Read, Write},
    net::{TcpListener, TcpStream},
    thread,
    time::Duration,
};

pub(super) type TestResult<T = ()> = Result<T, Box<dyn std::error::Error>>;
pub(super) type ServerTask = thread::JoinHandle<std::io::Result<String>>;
const REQUEST_READ_TIMEOUT_SECS: u64 = 5;
const REQUEST_CHUNK_BYTES: usize = 4096;
const HEADER_END_BYTES: usize = 4;
const TRUNCATED_BYTES: usize = 10;

pub(super) fn request() -> AiRequest {
    AiRequest {
        intent: AiIntent::Modify,
        context: DocumentContext {
            uri: "file:///unit.rs".into(),
            content: "let x = 1;".into(),
            cursor_offset: 4,
            diagnostics: vec!["unused".into()],
        },
        prompt: "Explain x".into(),
        history: Vec::new(),
    }
}

/* WHY: 実Ollamaへの接続を避け、HTTP境界の単体契約だけを検証する。 */
pub(super) fn server(status: &str, body: &str) -> TestResult<(String, ServerTask)> {
    server_with_length(status, body, body.len())
}

pub(super) fn truncated_server(body: &str) -> TestResult<(String, ServerTask)> {
    server_with_length("200 OK", body, body.len() + TRUNCATED_BYTES)
}

fn server_with_length(status: &str, body: &str, length: usize) -> TestResult<(String, ServerTask)> {
    server_with_bytes(status, body.as_bytes(), length)
}

pub(super) fn invalid_utf8_server() -> TestResult<(String, ServerTask)> {
    server_with_bytes("200 OK", b"\xff\n", 2)
}

fn server_with_bytes(status: &str, body: &[u8], length: usize) -> TestResult<(String, ServerTask)> {
    let listener = TcpListener::bind("127.0.0.1:0")?;
    let endpoint = format!("http://{}", listener.local_addr()?);
    let mut response = format!(
        "HTTP/1.1 {status}\r\nContent-Type: application/json\r\nContent-Length: {length}\r\nConnection: close\r\n\r\n"
    )
    .into_bytes();
    response.extend_from_slice(body);
    let task = thread::spawn(move || serve(listener, response));
    Ok((endpoint, task))
}

fn serve(listener: TcpListener, response: Vec<u8>) -> std::io::Result<String> {
    let (mut stream, _) = listener.accept()?;
    stream.set_read_timeout(Some(Duration::from_secs(REQUEST_READ_TIMEOUT_SECS)))?;
    let request = read_request(&mut stream)?;
    stream.write_all(&response)?;
    String::from_utf8(request).map_err(std::io::Error::other)
}

fn body_complete(data: &[u8]) -> std::io::Result<bool> {
    let Some(end) = data
        .windows(HEADER_END_BYTES)
        .position(|part| part == b"\r\n\r\n")
    else {
        return Ok(false);
    };
    let headers = String::from_utf8_lossy(&data[..end]);
    let mut size = 0;
    for line in headers.lines() {
        if let Some((name, value)) = line.split_once(':')
            && name.eq_ignore_ascii_case("content-length")
        {
            size = value
                .trim()
                .parse::<usize>()
                .map_err(std::io::Error::other)?;
        }
    }
    Ok(data.len() >= end + HEADER_END_BYTES + size)
}

fn read_request(stream: &mut TcpStream) -> std::io::Result<Vec<u8>> {
    let mut data = Vec::new();
    while !body_complete(&data)? {
        let mut chunk = [0; REQUEST_CHUNK_BYTES];
        let count = stream.read(&mut chunk)?;
        if count == 0 {
            return Err(std::io::Error::other(
                "request closed before its complete body",
            ));
        }
        data.extend_from_slice(&chunk[..count]);
    }
    Ok(data)
}

pub(super) fn join(task: ServerTask) -> TestResult<String> {
    task.join()
        .map_err(|_| std::io::Error::other("unit HTTP peer panicked"))?
        .map_err(Into::into)
}

pub(super) fn run(future: impl std::future::Future<Output = TestResult>) -> TestResult {
    tokio::runtime::Builder::new_current_thread()
        .enable_all()
        .build()?
        .block_on(future)
}
