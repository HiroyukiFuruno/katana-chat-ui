use kcu_linter::rules::{AcpContractRule, HttpStatusRule, VendorUiContractRule};
use std::path::Path;

#[test]
fn request_context_is_recognized_through_fields_and_recursive_helpers_are_rejected()
-> Result<(), syn::Error> {
    let source = "impl AiProvider for Provider { const LABEL: &str = \"fixture\"; fn execute(&self, request: AiRequest) { let context = request.context; } }";
    let syntax = syn::parse_file(source)?;
    assert!(AcpContractRule::lint(Path::new("src/provider.rs"), &syntax).is_empty());
    for source in [
        "impl AiProvider for Provider { fn execute(&self, request: AiRequest) { Self::cycle(request) } fn cycle(request: AiRequest) { Self::cycle(request) } }",
        "impl AiProvider for Provider { fn execute(&self, request: AiRequest) { Self::missing(request) } }",
        "impl AiProvider for Provider { fn execute(&self) {} }",
        "impl AiProvider for Provider { fn execute(&self, AiRequest { context }: AiRequest) { consume(context); } }",
    ] {
        let syntax = syn::parse_file(source)?;
        let failures = AcpContractRule::lint(Path::new("src/provider.rs"), &syntax);
        assert_eq!(failures.len(), 1, "{failures:?}");
        assert!(failures[0].message.contains("AiRequest.context"));
    }
    Ok(())
}

#[test]
fn uninitialized_locals_do_not_create_unchecked_http_responses() -> Result<(), syn::Error> {
    let syntax = syn::parse_file("fn sample() { let response; let ordinary = 42; }")?;
    assert!(HttpStatusRule::lint(Path::new("src/http.rs"), &syntax).is_empty());
    Ok(())
}

#[test]
fn parenthesized_vendor_fields_remain_prohibited_but_tuple_fields_do_not_match()
-> Result<(), syn::Error> {
    let syntax = syn::parse_file(
        "fn sample(state: State) { if (state.vendor_id) == \"vendor\" {} if state.0 == \"vendor\" {} }",
    )?;
    let failures = VendorUiContractRule::lint(Path::new("src/render.rs"), &syntax);
    assert_eq!(failures.len(), 1);
    assert!(failures[0].message.contains("vendor_id"));
    Ok(())
}

#[test]
fn dynamic_official_urls_are_not_mistaken_for_missing_evidence() -> Result<(), syn::Error> {
    for url in ["&url", "resolve_url()", "(resolve_url)()", "42"] {
        let source = format!(
            "fn sample() {{ let fact = FeatureCapabilityFact {{ support: CapabilitySupport::Supported, official_url: {url} }}; }}"
        );
        let syntax = syn::parse_file(&source)?;
        assert!(VendorUiContractRule::lint(Path::new("src/capability.rs"), &syntax).is_empty());
    }
    let syntax = syn::parse_file(
        "fn sample() { let fact = FeatureCapabilityFact { 0: CapabilitySupport::Supported }; let another = FeatureCapabilityFact { support: make_support(), official_url: None }; }",
    )?;
    assert!(VendorUiContractRule::lint(Path::new("src/capability.rs"), &syntax).is_empty());
    Ok(())
}
