use katana_chat_ui::{
    VendorCapabilityFact, VendorControlProvider, VendorFactRegistry, VendorUiState,
};

#[test]
fn supported_controls_without_reference_records_are_not_exposed()
-> Result<(), Box<dyn std::error::Error>> {
    let mut registry = VendorFactRegistry::builtin();
    let fact = registry
        .facts
        .first_mut()
        .ok_or("builtin facts must not be empty")?;
    let vendor_id = fact.vendor_id.clone();
    fact.model = VendorCapabilityFact::supported(vec!["model".into()], vec![], "missing reference");
    let controls = registry.vendor_controls(&VendorUiState::for_vendor(vendor_id));
    assert!(controls.model.is_none());
    Ok(())
}
