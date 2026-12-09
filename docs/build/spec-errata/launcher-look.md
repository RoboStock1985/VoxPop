# Errata: launcher-look

- SPEC 4.11 calls the colour class `Tokens`; 18.3.5 calls it `Palette`. Decision: `Tokens` (fields Bg, Surface, Raised, Line, LineStrong, Ink, Ink2, Ink3, Amber, AmberHover, AmberInk, Fail). test_palette.py checks all of them against index.css.
- SPEC 18.5.4 says the splash icon is "the ICO's 96 px frame". The ICO (4.13) has no 96 px frame (16,20,24,32,40,48,64,128,256). Decision: use the 128 px PNG frame at every scale, drawn scaled down (System.Drawing.Icon cannot decode PNG frames, so the launcher reads the ICO directory itself).
- 4.13: launcher version must equal config.VERSION ("0.0.1"). The skeleton had 0.1.0.0; changed assembly versions to 0.0.1.0 and added `Program.Version = "0.0.1"`. When config.VERSION changes, three places must change (test_launcher_version.py catches it).
- The hung and "not reporting progress" dialogs already existed as `ChoiceForm` (launcher-quit); restyled with Tokens (amber default button, red label on the risky second button) rather than made new.
