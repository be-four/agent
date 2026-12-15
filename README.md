# NEURALIS / 01
Android research laboratory for emergent communication. Five independent Gemini brains, a restricted channel and a virtual, externally influenced survival world. No autonomous scripted NPC fallback.

## Run
Install the debug APK from a successful Android workflow artifact. Open Setup, enter five distinct Gemini API keys and model IDs (use Discover to list available models), choose settings, then Begin. Keys are held only in process memory and never recorded. A model can be the same or different per agent. Each model must support generateContent and JSON output; vision mode additionally requires image input. A network failure freezes that agent's decisions, not an imitation brain. Pause before changing configuration. Exiting/backgrounding the app pauses new turns.

Default 30-second spacing, 60 calls per agent per experiment; actual free-tier quotas depend on Google project and model. Five keys may share a quota. Check Google pricing/limits before running. No automatic retries or switching to paid models. Weather is optional and uses a user-entered approximate location (default 20, 77); no location permission required. All physical risk is virtual.

## Design
Python owns the authoritative world, simultaneous decisions, private local observations, energy/health, resources, gates, and communication. Kotlin hosts Python with Chaquopy and a local-only WebView. Three.js draws interpolated state and captures individual camera views on demand. The rendered scene is not a separate decision engine. Five agent brains receive independent observations and private memory. JSON action vocabulary is an actuator interface, not the communication channel. Symbols are 0–15 with no supplied meanings. Gesture mode adds 0–7 unassigned poses. Control conditions: normal, silenced, random symbol substitution (labeled shuffled). These control conditions affect the numeric channel only; gestures and physical actions are residual channels. These restrictions do not prove novelty: covert movement signals, prior linguistic knowledge, and numerical encodings remain possible.

Settings: vision plus structured observations or structured only; random events and optional live weather; terminal or replacement generations; ephemeral or persistent memory; timed or continuous run; observer or manual intervention. Export journal to a user-chosen document. Journals contain environmental state, actual accepted signals, actions, outcomes and metrics; never API keys. Private memory remains in app storage only.

## Build
JDK 17, Android SDK 35, Gradle 8.10.2, Python 3.11, Node 22. Run npm install --prefix graphics and npm run --prefix graphics bundle, then gradle :app:assembleDebug. CI also runs Python unit tests. Three.js is bundled locally at build time. No CDN or browser network required. APK is debug signed, not a production release. Android 7+ (arm64-v8a, x86_64); WebGL2 required. Render quality is procedural, not scanned photorealism.

## Research limits
This is a virtual experiment, not a robot or a real-life survival test. Rules and random event generators are programmed; model decisions are not. Live weather data may be stale or unavailable. The model cannot guarantee invention of a new language. Compare independent repeated runs with the same seed across channel conditions and use unseen seeds for generalization. Current build has not been device-validated until an actual device test is performed.
