use std::process::Command;

#[test]
fn invalid_arguments_exit_before_initializing_a_native_window()
-> Result<(), Box<dyn std::error::Error>> {
    for args in [vec!["--unknown"], vec!["--smoke", "extra"]] {
        let result = Command::new(env!("CARGO_BIN_EXE_kcu-storybook"))
            .args(args)
            .output()?;
        assert_eq!(result.status.code(), Some(2));
        assert!(String::from_utf8(result.stderr)?.contains("usage: kcu-storybook"));
    }
    Ok(())
}

#[test]
fn smoke_without_private_display_exits_before_creating_a_window()
-> Result<(), Box<dyn std::error::Error>> {
    let result = Command::new(env!("CARGO_BIN_EXE_kcu-storybook"))
        .arg("--smoke")
        .env_remove("KCU_X11_HEADLESS")
        .env_remove("DISPLAY")
        .env_remove("WAYLAND_DISPLAY")
        .output()?;
    assert_eq!(result.status.code(), Some(1));
    assert!(String::from_utf8(result.stderr)?.contains("isolated Linux/Xvfb"));
    Ok(())
}
