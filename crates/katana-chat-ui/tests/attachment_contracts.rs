use katana_chat_ui::{Attachment, AttachmentPolicy, ChatInputDraft, FileResource, ImageResource};

fn draft_with_all_attachments() -> ChatInputDraft {
    let mut draft = ChatInputDraft::new();
    draft.add_attachment(Attachment::text("note", "context"));
    draft.add_attachment(Attachment::file(FileResource::new(
        "file:///note.txt",
        "text/plain",
        "file context",
        12,
    )));
    draft.add_attachment(Attachment::image(ImageResource::new(
        "image/png",
        "data:image/png;base64,AA==",
        1,
    )));
    draft.add_attachment(Attachment::unsupported("archive", "unsupported format"));
    draft
}

#[test]
fn attachment_policy_reports_only_rejected_resources_in_draft_order() {
    let draft = draft_with_all_attachments();
    let accepted = draft.validate_attachments(&AttachmentPolicy::default());
    assert_eq!(accepted.unsupported_reasons(), ["unsupported format"]);
    let files = draft.validate_attachments(&AttachmentPolicy::text_and_files_only("no images"));
    assert_eq!(
        files.unsupported_reasons(),
        ["no images", "unsupported format"]
    );
    let text = draft.validate_attachments(&AttachmentPolicy::text_only("text required"));
    assert_eq!(
        text.unsupported_reasons(),
        ["text required", "text required", "unsupported format"]
    );
    assert!(!text.is_valid());
}

#[test]
fn empty_validation_and_resource_removal_preserve_supported_content() {
    let mut draft = draft_with_all_attachments();
    assert!(draft.remove_attachment(99).is_none());
    assert!(matches!(
        draft.remove_attachment(3),
        Some(Attachment::Unsupported(_))
    ));
    assert!(
        draft
            .validate_attachments(&AttachmentPolicy::all_supported())
            .is_valid()
    );
    let blocks = draft.to_acp_content_blocks();
    assert_eq!(blocks, supported_acp_blocks());
    assert!(katana_chat_ui::input::AttachmentValidation::default().is_valid());
}

fn supported_acp_blocks() -> Vec<katana_acp_client::AcpContentBlock> {
    vec![
        katana_acp_client::AcpContentBlock::Text(katana_acp_client::AcpTextContent::new("context")),
        katana_acp_client::AcpContentBlock::EmbeddedResource(
            katana_acp_client::AcpEmbeddedResource::new(
                "file:///note.txt",
                "text/plain",
                "file context",
            ),
        ),
        katana_acp_client::AcpContentBlock::Image(katana_acp_client::AcpImageContent::new(
            "image/png",
            "data:image/png;base64,AA==",
        )),
    ]
}

#[test]
fn existing_file_uri_is_not_prefixed_twice() {
    for path in ["/note.txt", "file:///note.txt"] {
        let request = ChatInputDraft::request_path_drop(path, "text/plain");
        assert_eq!(
            request,
            katana_chat_ui::PathDropRequest::new("file:///note.txt", "text/plain")
        );
    }
}

#[test]
fn unsupported_attachments_do_not_become_acp_content() {
    let draft = draft_with_all_attachments();
    let blocks = draft.to_acp_content_blocks();
    assert_eq!(blocks.len(), 3);
    assert!(
        blocks
            .iter()
            .all(|block| !format!("{block:?}").contains("unsupported format"))
    );
    assert_eq!(draft.attachments.len(), 4);
}
