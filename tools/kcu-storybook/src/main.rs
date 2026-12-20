mod app;
mod args;
mod error;
mod scenario;
mod smoke_admission;

use args::StorybookArgs;

fn main() -> eframe::Result<()> {
    let args = StorybookArgs::from_env();
    smoke_admission::validate(args.smoke)?;
    app::run(args)
}
