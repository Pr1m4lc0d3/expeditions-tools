# Notes for agents

- Never run `docs_traxx.py --vanilla` (without `--plan`) against a player's live `initial.pak` to "check" it. Test with
  `test_docs_traxx.py` on a copy.
- The plugin source in `plugin/` is synced from the development copy by `sync_docs_traxx.py` (Toolkit). That script
  removes machine paths and the real track maker's brand name. Edit the development copy, then sync. Never hand-edit both.
- The set's tire must keep `SoftForceScale="0.117"`: it is how the plugin recognizes a track unit.
- The model's moving parts (`link00`..`link54`, `sprocket`, `idler_p`, `idler_n`, `bogie_p`, `bogie_n`) carry no rotation
  of their own. The game mirrors a passenger-side wheel by flipping each part's own axes, so a part with its own rotation
  turns inside out. Keep every part baked in unit space; the plugin moves them.
