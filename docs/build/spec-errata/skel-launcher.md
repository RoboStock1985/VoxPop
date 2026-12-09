# skel-launcher errata
- SPEC 4.13 (make_icon.py frames 16,20,24,32,40,48,64,128,256): the copied LyreBird script writes 16,24,32,48,64,128,256. Decision: left as is; the art and frame list are replaced in unit icon-mark.
- SPEC 2.3 names the launcher port fallbacks 8681-8685; VoxPop.cs only has DefaultPort (8680) and the "8680-8685" text in DescribeError; fallback logic lives in the engine. Decided: nothing more to change here.
- Splash tagline "MUSIC + SFX ON YOUR GPU" is not a rename item; decided "AUDIOBOOKS + VOICES ON YOUR GPU". Assembly description now "text-to-speech studio".
- Launcher header X-LB-Launcher became X-VP-Launcher; engine unit must match.
