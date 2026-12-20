use super::StandardUiContractMatcher as Matcher;
use std::path::Path;

#[test]
fn identifies_renderer_host_widget_and_tool_locations() {
    let renderer = Matcher::new(Path::new(r"repo\crates\katana-chat-ui-floem\src\widget.rs"));
    assert!(renderer.is_floem_renderer());
    assert!(renderer.is_standard_widget_file());
    assert!(!renderer.is_manual_host());
    assert!(!renderer.is_tool_source());
    let host = Matcher::new(Path::new("repo/tools/manual-host-egui/src/main.rs"));
    assert!(host.is_manual_host());
    assert!(host.is_tool_source());
    assert!(!host.is_floem_renderer());
    assert!(!host.is_standard_widget_file());
}

#[test]
fn text_collapsing_requires_both_a_standard_type_and_a_textual_name() -> Result<(), syn::Error> {
    for (source, expected) in [
        (
            "fn message_text(value: &ChatUiMessageSurface) -> String",
            true,
        ),
        ("fn vendor_row(value: &VendorControlItem) -> String", true),
        ("fn render(value: &ChatUiSurface) -> String", false),
        ("fn message_text(value: &str) -> String", false),
    ] {
        let signature: syn::Signature = syn::parse_str(source)?;
        assert!(Matcher::returns_string(&signature.output));
        assert_eq!(Matcher::is_standard_ui_text_collapse(&signature), expected);
    }
    let signature: syn::Signature = syn::parse_str("fn render()")?;
    assert!(!Matcher::returns_string(&signature.output));
    let signature: syn::Signature = syn::parse_str("fn render() -> usize")?;
    assert!(!Matcher::returns_string(&signature.output));
    Ok(())
}

#[test]
fn named_and_tuple_chat_surfaces_have_explicit_missing_fields() -> Result<(), syn::Error> {
    let complete: syn::ItemStruct = syn::parse_str(
        "struct ChatUiSurface { messages: (), composer: (), usage: (), vendor_controls: () }",
    )?;
    assert!(Matcher::missing_chat_surface_fields(&complete).is_empty());
    let tuple: syn::ItemStruct = syn::parse_str("struct ChatUiSurface(());")?;
    assert_eq!(
        Matcher::missing_chat_surface_fields(&tuple),
        vec!["messages", "composer", "usage", "vendor_controls"]
    );
    Ok(())
}

#[test]
fn override_arguments_require_the_send_icon_constructor() -> Result<(), syn::Error> {
    for (source, expected) in [
        ("SvgIcon::new(\"send\")", true),
        ("SvgIcon::new(&(\"send\"))", true),
        ("SvgIcon::new(\"stop\")", false),
        ("SvgIcon::new(42)", false),
        ("SvgIcon::new()", false),
        ("Other::new(\"send\")", false),
        ("new(\"send\")", false),
        ("(factory())(\"send\")", false),
        ("42", false),
    ] {
        let expr: syn::Expr = syn::parse_str(source)?;
        assert_eq!(Matcher::is_send_icon_override_arg(&expr), expected);
    }
    let empty = syn::Expr::Path(syn::ExprPath {
        attrs: Vec::new(),
        qself: None,
        path: syn::Path {
            leading_colon: None,
            segments: syn::punctuated::Punctuated::new(),
        },
    });
    assert!(!Matcher::is_svg_icon_new_call(&empty));
    Ok(())
}

#[test]
fn diagnostics_match_only_prohibited_identifiers_and_literals() {
    assert!(Matcher::claims_manual_completion("標準UI 完了"));
    assert!(!Matcher::claims_manual_completion("reference completed"));
    assert!(Matcher::is_prohibited_manual_seed_literal(
        "Floem host 応答"
    ));
    assert!(!Matcher::is_prohibited_manual_seed_literal(
        "ordinary reply"
    ));
    assert!(Matcher::is_prohibited_standard_widget_identifier(
        "settings_icon"
    ));
    assert!(!Matcher::is_prohibited_standard_widget_identifier(
        "send_icon"
    ));
    assert!(Matcher::is_prohibited_standard_widget_literal("debug"));
    assert!(!Matcher::is_prohibited_standard_widget_literal("message"));
}

#[test]
fn diagnostics_match_only_prohibited_popup_widths() -> Result<(), syn::Error> {
    for (source, expected) in [
        ("DEBUG_POPUP_WIDTH", true),
        ("value", false),
        ("module::DEBUG_POPUP_WIDTH", false),
        ("42", false),
    ] {
        let expr: syn::Expr = syn::parse_str(source)?;
        assert_eq!(Matcher::is_debug_popup_width_arg(&expr), expected);
    }
    Ok(())
}
