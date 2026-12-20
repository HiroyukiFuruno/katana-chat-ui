#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(crate) struct StorybookArgs {
    pub(crate) smoke: bool,
}

impl StorybookArgs {
    pub(crate) fn from_env() -> Self {
        let values: Vec<_> = std::env::args().skip(1).take(2).collect();
        let Some(args) = Self::parse(&values) else {
            eprintln!("usage: kcu-storybook [--smoke]");
            std::process::exit(2)
        };
        args
    }

    fn parse(values: &[String]) -> Option<Self> {
        match values {
            [] => Some(Self { smoke: false }),
            [flag] if flag == "--smoke" => Some(Self { smoke: true }),
            _ => None,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::StorybookArgs;

    #[test]
    fn parses_interactive_and_smoke_modes() {
        assert_eq!(
            StorybookArgs::parse(&[]),
            Some(StorybookArgs { smoke: false })
        );
        assert_eq!(
            StorybookArgs::parse(&["--smoke".into()]),
            Some(StorybookArgs { smoke: true })
        );
        assert_eq!(StorybookArgs::parse(&["--other".into()]), None);
        assert_eq!(
            StorybookArgs::parse(&["--smoke".into(), "--smoke".into()]),
            None
        );
    }
}
