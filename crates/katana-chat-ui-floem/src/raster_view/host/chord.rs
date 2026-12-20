use floem::{
    event::Event,
    keyboard::{Key, KeyEventExtModifierSupplement, Modifiers, NamedKey},
};

/* WHY: Linux の初回 Ctrl+V では修飾フラグと制御文字が同時に欠落することがある。
同一ビューの連続するキー押下だけを根拠にし、通常の V は変更しない。 */
#[derive(Default)]
pub(super) struct ControlPress(bool);

impl ControlPress {
    pub(super) fn clear(&mut self) {
        self.0 = false;
    }

    pub(super) fn consume_paste(&mut self, event: &Event) -> bool {
        match event {
            Event::KeyDown(e) if cfg!(target_os = "linux") => self.down(
                &e.key.logical_key,
                &e.key.key_without_modifiers(),
                e.key.text.as_deref(),
                e.key.text_with_all_modifiers(),
                e.modifiers,
                e.key.repeat,
            ),
            Event::KeyUp(_)
            | Event::FocusLost
            | Event::WindowLostFocus
            | Event::PointerDown(_)
            | Event::ImeCommit(_)
            | Event::ImePreedit { .. }
            | Event::ImeDisabled => {
                self.clear();
                false
            }
            _ => false,
        }
    }

    fn down(
        &mut self,
        key: &Key,
        base: &Key,
        text: Option<&str>,
        all: Option<&str>,
        modifiers: Modifiers,
        repeat: bool,
    ) -> bool {
        let control = Key::Named(NamedKey::Control);
        let prior = self.0;
        self.0 = key == &control
            && base == &control
            && !repeat
            && !modifiers.alt()
            && !modifiers.shift()
            && !modifiers.meta()
            && !modifiers.altgr();
        prior
            && !repeat
            && modifiers.is_empty()
            && key == &Key::Character("v".into())
            && base == key
            && text == Some("v")
            && all == text
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn press(state: &mut ControlPress) {
        let ctrl = Key::Named(NamedKey::Control);
        assert!(!state.down(&ctrl, &ctrl, None, None, Modifiers::empty(), false));
    }

    fn letter(state: &mut ControlPress, value: &str, mods: Modifiers, repeat: bool) -> bool {
        let key = Key::Character(value.into());
        state.down(&key, &key, Some(value), Some(value), mods, repeat)
    }

    #[test]
    fn only_the_next_plain_v_after_control_recovers_the_missing_modifier() {
        let mut state = ControlPress::default();
        assert!(!letter(&mut state, "v", Modifiers::empty(), false));
        press(&mut state);
        assert!(letter(&mut state, "v", Modifiers::empty(), false));
        assert!(!letter(&mut state, "v", Modifiers::empty(), false));
        for (key, mods, repeat) in [
            ("v", Modifiers::SHIFT, false),
            ("v", Modifiers::ALT, false),
            ("v", Modifiers::empty(), true),
            ("c", Modifiers::empty(), false),
            ("日本語", Modifiers::empty(), false),
        ] {
            press(&mut state);
            assert!(!letter(&mut state, key, mods, repeat));
            assert!(!letter(&mut state, "v", Modifiers::empty(), false));
        }
    }

    #[test]
    fn release_focus_and_composition_cancel_the_pending_key() {
        let mut state = ControlPress::default();
        press(&mut state);
        state.clear();
        assert!(!letter(&mut state, "v", Modifiers::empty(), false));
        for event in [
            Event::FocusLost,
            Event::WindowLostFocus,
            Event::ImeCommit("日".into()),
            Event::ImeDisabled,
        ] {
            press(&mut state);
            assert!(!state.consume_paste(&event));
            assert!(!letter(&mut state, "v", Modifiers::empty(), false));
        }
    }
}
