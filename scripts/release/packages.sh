#!/usr/bin/env bash

release_adapters=(katana-chat-ui-egui katana-chat-ui-floem katana-chat-ui-gpui)
release_packages=(katana-acp-client katana-chat-ui "${release_adapters[@]}")

registry_status() {
  python3 -B "$(dirname "${BASH_SOURCE[0]}")/registry_status.py" "$1" "$2"
}
