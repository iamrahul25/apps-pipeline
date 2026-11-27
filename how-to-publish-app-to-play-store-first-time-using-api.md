# How to publish a NEW app to Google Play for the first time (using the API)

Checklist for taking an app from "builds on my machine" to "submitted for review on Google Play".
Go through it top to bottom. For each step: **verify** it is done (the "Verify" line), and if not, **do** it.

Worked example used throughout: **TaskWise** (`task-wise`, package `com.nightwise.taskwise`, first published 2026-11-27).

> **Hard limits of the Google Play API. Know these before you start.**
> 1. The API **cannot create an app.** Step 7 (create the app) is always done by hand in Play Console.
> 2. The API **cannot fill in the "App content" declarations** (content rating questionnaire, target audience,
>    ads, app access, data safety form, government apps, financial features, health). Step 9 is done by hand.
> 3. While an app has **never been published**, the API only accepts **draft** releases. The final
>    "Send for review" click is done in Play Console (step 11).
> 4. **New personal developer accounts** (created after 13 Nov 2023) must run a **closed test with at least 12
>    testers for 14 days** before they can apply for production access. If the account has that restriction,
>    publish to a closed testing track first (`--track alpha`), not `production`.
>
> Everything else (store listing text, icon, feature graphic, screenshots, contact details, the `.aab`, the release
> and release notes) is uploaded by `first_publish.py`.

---

## 0. Files and tools involved

| What | Where |
| --- | --- |
| Build + upload pipeline | `C:/all-projects/apps-pipeline/app.py` |
| First-publish script (listing + graphics + first .aab) | `C:/all-projects/apps-pipeline/first_publish.py` |
| App registry | `C:/all-projects/apps-pipeline/all-app.json` |
| Secrets: keystore paths/passwords, package, .aab path | `C:/all-projects/apps-pipeline/.env` (git-ignored) |
| Keystores + Play service-account JSON | `C:/Users/conne/.android-keys/` (back these up!) |
| Store assets for an app | `<app>/play-store/` (`listing.json`, `icon-512.png`, `feature-graphic.png`, `screenshots/*.png`) |
| Privacy policy site | one GitHub Pages repo per app, e.g. `iamrahul25/task-wise-pages` |

One-time account setup (service account JSON, Play Console permissions) is in `README.md` →
"One-time setup". Verify: `PLAY_SERVICE_ACCOUNT_JSON` in `.env` points to an existing file.

---

## 1. Give the app a real package name

Play rejects `com.example.*` and `com.anonymous.*`, and the package can **never change** after the first upload.

- **Verify:** `applicationId` in `app/build.gradle.kts` (native) or `android.package` in `app.json` (Expo) is real,
  e.g. `com.nightwise.<appname>`.
- **Do:** change `applicationId` only (the Kotlin `namespace` can stay as it is). If a helper script launches the
  activity by component name, the activity class keeps the *namespace* package
  (TaskWise: `com.nightwise.taskwise/com.example.first_app.MainActivity`).
- `versionName` must be `MAJOR.MINOR.PATCH` (e.g. `1.0.0`) and `versionCode` starts at `1`.

## 2. Register the app in the pipeline

- **Verify:** `python app.py list` shows the app.
- **Do:** add an entry to `all-app.json` (copy `task-wise`/`scroll-guard` for native apps, others for Expo) with its
  own `<PREFIX>_*` env names and `keystore_name`. Add empty `<PREFIX>_*` lines to `.env.example`.

## 3. Create the upload keystore and save it in `.env`

- **Verify:** `<PREFIX>_UPLOAD_STORE_FILE` exists, and `python app.py preflight <app> --aab` shows ✅ for the signing checks.
- **Do (interactive terminal):** `python app.py keygen <app>`. It creates a PKCS12 keystore in `~/.android-keys/`
  and writes `STORE_FILE`, `KEY_ALIAS`, `STORE_PASSWORD` and `KEY_PASSWORD` into `.env`.
- **Do (non-interactive, as was done for TaskWise):**
  `keytool -genkeypair -storetype PKCS12 -keystore C:/Users/conne/.android-keys/<app>-upload.keystore -alias <app> -keyalg RSA -keysize 2048 -validity 10000 -dname "CN=<App>, O=Night-Wise"`
  with a random 24-char password, then add the six `<PREFIX>_*` lines to `.env` yourself:
  ```dotenv
  # TaskWise (task-wise)
  TASK_WISE_UPLOAD_STORE_FILE=C:/Users/conne/.android-keys/task-wise-upload.keystore
  TASK_WISE_UPLOAD_KEY_ALIAS=task-wise
  TASK_WISE_UPLOAD_STORE_PASSWORD=<random>
  TASK_WISE_UPLOAD_KEY_PASSWORD=<same as store password, PKCS12>
  TASK_WISE_PACKAGE_NAME=com.nightwise.taskwise
  TASK_WISE_AAB_PATH=C:/all-projects/task-wise/release/app-release.aab
  ```
- **Back up** the keystore file and its password (e.g. password manager + cloud drive). Losing it means an
  upload-key reset through Google support.
- Never create a new keystore for an app that is **already** on Play; it won't be able to sign updates.

## 4. Build the signed release `.aab`

- **Verify:** `python app.py verify <app> aab` prints `MATCH: signed with the upload key` and the right package.
- **Do:** `python app.py aab <app>` (first build keeps versionCode 1; later builds auto-bump).
  - If the code-check step fails with `'gradlew' is not recognized`, run the tests yourself
    (`gradlew.bat testDebugUnitTest` in the app folder) and rebuild with `--skip-checks`.
- Output: `<app>/release/app-release.aab`, recorded in `build-history.json`.

## 5. Store graphics and screenshots

All go in `<app>/play-store/`. Requirements Play enforces:

| Asset | Requirement |
| --- | --- |
| `icon-512.png` | 512×512 PNG, 32-bit (RGBA), ≤ 1 MB |
| `feature-graphic.png` | 1024×500 PNG/JPG, no transparency |
| `screenshots/*.png` | 2–8 phone screenshots, each side 320–3840 px, **long side ≤ 2× short side** |

- **Verify:** `python first_publish.py <app> --check` (it checks sizes, counts and text lengths).
- **Do (what was done for TaskWise):**
  1. Boot an emulator: `emulator -avd Pixel_10`, install the debug APK.
  2. Seed realistic demo data (for a debug build: `adb push tasks.json /data/local/tmp/` then
     `adb shell run-as <package> cp /data/local/tmp/tasks.json files/tasks.json`).
  3. Turn on a clean status bar with System UI demo mode
     (`adb shell settings put global sysui_demo_allowed 1`, then broadcasts `com.android.systemui.demo`
     `enter` / `clock -e hhmm 0930` / `battery -e level 100` / `notifications -e visible false`).
  4. `adb exec-out screencap -p > shot.png` on each main screen (light and dark theme).
  5. Modern phones capture 1080×2424 (ratio 2.24), which is **too tall for Play**. Frame each one on a
     1080×1920 gradient canvas with a caption (Pillow script), which also makes them look like store marketing shots.
  6. Feature graphic: gradient + icon + app name + tagline at 1024×500.

## 6. Privacy policy and listing text

- Play requires a **public privacy policy URL** for every app, even ones that collect nothing.
- **Verify:** the URL in `listing.json` → `privacyPolicyUrl` opens in a browser.
- **Do:** create a `<app>-pages` repo with `index.html` + `privacy-policy.html`, push it, and enable Pages:
  ```bash
  gh repo create iamrahul25/<app>-pages --public --source . --push
  gh api -X POST repos/iamrahul25/<app>-pages/pages -f "source[branch]=main" -f "source[path]=/"
  ```
  The site can take about 1 minute to go live. TaskWise: <https://iamrahul25.github.io/task-wise-pages/privacy-policy.html>
- Write `<app>/play-store/listing.json` (copy `C:/all-projects/task-wise/play-store/listing.json`):
  title ≤ 30 chars, short description ≤ 80, full description ≤ 4000, contact email/website, release notes.

## 7. Create the app in Play Console (manual, the API can't do it)

- **Verify:** `python first_publish.py <app> --skip-aab` does **not** say `does not exist in Play Console yet`.
- **Do:** <https://play.google.com/console> → **Create app**:
  - App name (same as listing title), **package name** (type it, click **Check availability**, it must say
    "Package name available"), default language (same as `defaultLanguage`), **App** (not game), **Free**.
  - Leave "automatic protection" (installer check) on, the default.
  - Tick the declarations (Developer Program Policies, US export laws) → **Create app**.
  - Direct URL: `https://play.google.com/console/u/0/developers/<developer-id>/create-new-app`
    (Night Wise developer id: `9025112215209165788`). This can be done with Claude in Chrome when you are signed in
    and have said yes to the declarations.
  - The new app's Dashboard says whether the account must "complete a closed test, and apply for production access".
    Night Wise **does** have this restriction (seen 2026-11-27).
- The service account sees the new app at once if it has **account-level** permissions. If it only has per-app
  permissions, add the new app under **Users and permissions** → the service account → **App permissions**
  (allow up to 24 h if you then get `The caller does not have permission`).

## 8. Upload listing, graphics and the first `.aab` with the API

```bash
python first_publish.py <app>                   # production track (default)
python first_publish.py <app> --track alpha     # closed testing, for accounts that need the 12-tester test first
python first_publish.py <app> --track internal  # internal testing only
```
It sets store details (language, contact email, website), the listing text, icon, feature graphic, screenshots,
uploads the `.aab`, and creates the release with release notes. If Play refuses a completed release on a
never-published app, the script saves it as a **draft** instead. (For TaskWise, the `internal` track accepted a
**completed** release straight away.)

- **Verify:** Play Console → **Grow users > Store presence > Main store listing** shows the text and graphics, and
  **Test and release > <track>** shows a draft release with versionCode 1.

## 9. "App content" declarations (manual, once per app)

Play Console → **Policy and programs > App content** (or the "Set up your app" checklist on the Dashboard). For a simple
offline app like TaskWise:

| Section | Answer for TaskWise |
| --- | --- |
| Privacy policy | the GitHub Pages URL from step 6 |
| App access | All functionality is available without special access |
| Ads | No, the app does not contain ads |
| Content rating | Questionnaire → category *All other app types* → answer No to everything → rated *Everyone / 3+* |
| Target audience | 18 and over (avoids the Families policy). Not designed for children. |
| Data safety | Does the app collect or share user data? **No** (data stays on the device; Android's own backup doesn't count). |
| Government apps | No |
| Financial features | My app doesn't provide any financial features |
| Health apps | Not a health app |
| News app | No |
| Advertising ID | No (app doesn't use it; target SDK 33+) |

Also on the Dashboard: **Store settings** → category (*Productivity*), tags, contact email (already set by the script).
The API does **not** set the category; it's the "Select an app category and provide contact details" dashboard task.

Notes from doing this in the browser (2026-11-27):
- Each declaration is opened from **Policy and programs > App content** with its **Start** button
  (`.../app/<app-id>/app-content/overview`); guessed URLs like `.../app-content/ads` redirect home.
- "App access" is now called **Sign in details**.
- The content rating questionnaire asks for an email (use the developer contact email) and IARC terms agreement.
- After each Save, Play shows "Go to Publishing overview?". Click **Not now**.
- Health apps and Financial features have an "Or: my app doesn't provide any …" checkbox at the bottom.
- Play's privacy policy page says the policy must also be linked **inside the app**. Add a link in Settings.

- **Verify:** Dashboard shows no remaining "Set up your app" tasks.

## 10. Countries / regions

**Test and release > Production > Countries/regions** → **Add countries/regions** → select all (or the ones you want).
Without this the release can't go to review. Same for a closed testing track, plus a tester list (email list or Google Group).

## 11. Send for review

1. **Test and release > <track>** → open the draft release → **Next** → fix any errors/warnings shown → **Save**.
2. **Publishing overview** → **Send N changes for review** → confirm.
3. **Verify:** Publishing overview shows "In review". Reviews of new apps usually take 1–7 days; you get an email.

After the first release has been published, every later update can be done fully by API:
`python app.py aab <app>` (bumps the version) → `python app.py upload <app> --track production --notes "..."`.

## 12. Closed test (accounts that need it before production)

1. **Test and release > Closed testing > Closed testing - Alpha > Manage track.**
2. **Countries / regions** tab → Add countries / regions → tick the header box (all) → **Save**.
3. **Testers** tab → Email lists → tick an existing list (Night Wise: "Email List - Testors") → **Save**.
4. Upload the release via the API: `python app.py upload <app> --track alpha --notes "..."`.
   On a never-published app Play rejects a completed release **at commit time**
   (`Only releases with status draft may be created on draft app`); `app.py` now retries as a draft.
5. Track page → **Edit release** → **Next** → check the warnings (missing deobfuscation file and native debug symbols are only warnings) → **Save**.
6. **Publishing overview** → **Submit N changes for review** → **Send changes for review**. The first submission
   includes the store listing and every App content declaration.
7. After approval, share the opt-in link from the Testers tab. Production access needs 12+ testers opted in for
   14 continuous days, then **Dashboard > Apply for production** (asks questions about the test).

## Expo / React Native apps: extra checks (learned on Scroll the Geeta, 2026-11-27)

- **Placeholder icons.** `npx create-expo-app` ships default icons (blue "A" chevron, grid splash). Open
  `assets/icon.png`, `android-icon-*.png` and `splash-icon.png` before building; replace them all
  (adaptive foreground must fit the inner 66% safe zone). Rebuild with `--prebuild` so `android/` picks them up.
- **Package name** goes in `app.json` → `expo.android.package`, plus `"versionCode": 1`.
- **Permissions you didn't ask for.** After the first build, list them:
  `grep uses-permission android/app/build/intermediates/merged_manifest/release/*/AndroidManifest.xml`.
  `expo-audio` adds `RECORD_AUDIO` and a `mediaPlayback` foreground service by default. A foreground service makes Play
  demand a **Foreground service permissions** declaration (with a demo video). If the app only plays audio in the
  foreground, configure the plugin in `app.json`:
  `["expo-audio", {"microphonePermission": false, "recordAudioAndroid": false, "enableBackgroundPlayback": false}]`
  and add `"blockedPermissions": ["android.permission.RECORD_AUDIO", "android.permission.SYSTEM_ALERT_WINDOW"]`
  under `expo.android`. Do this **before the first upload**; once a bundle with the service is on any track, the
  declaration stays required until every active release is replaced.
- **`EBUSY: resource busy or locked, rmdir '.../android'`** on `--prebuild`: something holds `android/` open
  (a shell whose current directory is inside it, a Gradle daemon, Explorer). `cd` elsewhere and run
  `android/gradlew.bat --stop`, then retry.
- **First native build is slow** (~18 min: C++ for 4 ABIs). Later builds reuse the cache (~10 min). Run them in the
  background. Chrome can freeze while Gradle saturates the CPU.
- `expo prebuild` rewrites the `android`/`ios` npm scripts in `package.json`; restore them afterwards
  (keep the pipeline's version bump).
- The pipeline refuses `--no-bump` if `build-history.json` already records that versionCode, even if it was never uploaded.
- Pillow can't shape Devanagari conjuncts (no raqm). In generated graphics use words without conjuncts (e.g. "गीता").
- Content rating: if the app **streams** anything (audio, images), answer *Online content: Yes*; follow-ups ask about
  violence/sexuality/language/drugs in that content.
- Play may show "Unable to turn on automatic protection" after Create app. The app is still created; turn it on later
  under *Protected with Play*.

## Troubleshooting

| Problem | Fix |
| --- | --- |
| `Package not found` / `does not exist in Play Console yet` | Step 7, or the service account lacks permission on the new app. |
| `Only releases with status draft may be created on draft app` | Expected on a never-published app; the script saves a draft. Finish with steps 9–11. |
| Screenshot rejected for aspect ratio | Long side must be ≤ 2× short side; frame it (step 5). |
| `You need to use a different package name` | `com.example.*` or a package used by someone else; change `applicationId` (step 1). |
| Production track greyed out / "apply for production" | New personal account: run a closed test with 12+ testers for 14 days, then apply in Dashboard. |
| `APK/AAB signed with wrong key` | `.aab` wasn't built with the upload keystore in `.env`; rebuild with `python app.py aab <app>`. |
| `targetSdkVersion` too low | Play requires a recent target SDK; update `targetSdk` and rebuild. |

## TaskWise status log

| Step | Status (2026-11-27) |
| --- | --- |
| 1 Package | `com.nightwise.taskwise`, version 1.0.0 (1) |
| 2 Pipeline entry | `task-wise` in `all-app.json` |
| 3 Keystore | `~/.android-keys/task-wise-upload.keystore`, alias `task-wise`, SHA-256 `D3:54:04:F0:…:F4:D0`, values in `.env` |
| 4 AAB | `C:/all-projects/task-wise/release/app-release.aab` (7.5 MB), signature + package verified |
| 5 Graphics | `task-wise/play-store/` icon, feature graphic, 7 screenshots |
| 6 Privacy policy | <https://iamrahul25.github.io/task-wise-pages/privacy-policy.html> |
| 7 Create app | ✅ created in Play Console (app id `4973077009300418043`). The account needs a closed test before production |
| 8 API upload | ✅ listing, icon, feature graphic, 7 screenshots; versionCode 1 **available to internal testers** |
| Privacy link in app | ✅ Settings > About > "Privacy policy" (1.0.1) |
| Closed test | ✅ Closed testing - Alpha: all 177 countries, tester list "Email List - Testors" (38), release 1.0.1 (versionCode 2); **14 changes sent for review 2026-11-27** |
| 9 App content | ✅ all declarations saved (privacy policy, sign-in: not restricted, no ads, rating questionnaire → All ages, 18+, data safety: none collected/shared, no ad ID, not gov/financial/health) + Store settings category Productivity. Dashboard setup section complete |
| Next | ⏳ review passes → 12+ testers opt in via the join link (Testers tab) → keep 14 days → Dashboard > Apply for production → production countries → release → send for review |

## Scroll the Geeta status log

| Step | Status (2026-11-27) |
| --- | --- |
| Package / keystore | `com.nightwise.scrollthegeeta`, `~/.android-keys/scroll-the-geeta-upload.keystore` (alias `scroll-the-geeta`), `SCROLL_GEETA_*` in `.env` |
| Assets | new lotus icon set, `scroll-the-geeta/play-store/` (7 screenshots, feature graphic, listing.json) |
| Privacy | <https://iamrahul25.github.io/scroll-the-geeta-pages/privacy-policy.html>, linked in Library screen |
| Play app | created (app id `4975645405940600304`); listing + 1.0.1 (vc 2) uploaded to internal via `first_publish.py` |
| App content | privacy, sign-in, ads, rating (All ages; online content = streamed audio), 18+, data safety none, ad ID no, gov/finance/health no; category Books & Reference |
| Releases | 1.0.2 (vc 3, no mic, no foreground service) replaced 1.0.1 on internal and is the closed (Alpha) draft → confirmed in Console. Replacing 1.0.1 cleared the Foreground service declaration |
| Closed test | all 177 countries + "Email List - Testors"; **14 changes sent for review 2026-11-27** |
| Next | review passes → 12+ testers opt in for 14 days → apply for production. Confirm translator/commentator rights (plan.md TODO) before production |

## Phone + Wear OS app on one listing (learned on Watch Wise, 2026-11-27)

- Both apps use the **same applicationId and upload key**, with separate versionCode series
  (Watch Wise: phone `1xxxxxx`, watch `2xxxxxx`). In `all-app.json` set `"module"` to the phone module and add the
  watch module under `"extra_bundles"` with `"track_prefix": "wear:"`. `python app.py aab <app>` then builds both, and
  `python app.py upload <app> --track alpha` sends phone -> `alpha`, watch -> `wear:alpha` in one edit.
- `"unsigned_modules": [":watchfaces:"]` keeps the signing init script away from modules that must keep their own key
  (Watch Face Push APKs must NOT be signed with the app key).
- Play Console: **Test and release > Advanced settings > Form factors > Add form factor > Wear OS**. The Wear OS
  form factor has `wear:beta`, `wear:internal`, `wear:production` but **no closed track**: create one in
  Closed testing (form-factor picker "Wear OS only") > **Create track**, name `alpha` -> API track `wear:alpha`.
- Wear needs its own countries + testers on that track, Wear screenshots (square, >= 384 px; `first_publish.py`
  uploads `images.wearScreenshots`), then Form factors > **Opt-in to Wear OS** (agree to the Wear review policy).
- The draft releases show "fix errors" until App content (financial features, health) is done; then Edit release >
  Next > Save works with only the deobfuscation / debug-symbol warnings.

## Watch Wise status log

| Step | Status (2026-11-27) |
| --- | --- |
| Package / keystore | `com.nightwise.watchwise`; `~/.android-keys/watch-wise-upload.keystore` (alias `watch-wise`), `WATCH_WISE_*` in `.env` |
| Builds | phone 1.0.0 (1000002) `release/app-release.aab`, watch 1.0.0 (2000002) `release/wear-release.aab`; health perms debug-only |
| Assets | `watch-wise/play-store/` (generated by `watch-wise/tools/gen_store_assets.py`): icon, feature graphic, 4 phone + 4 Wear screenshots |
| Privacy | <https://iamrahul25.github.io/watch-wise-pages/privacy-policy.html>, linked on the phone home screen |
| Play app | app id `4973407270299274357`; Wear OS form factor opted in; category Personalization |
| App content | all done (no ads, not restricted, rating All ages/Everyone, 18+, data safety none, no ad ID, not gov/finance/health) |
| Closed test | phone `alpha` + `wear:alpha`: 178 countries, "Email List - Testors"; **21 changes sent for review 2026-11-27** |
| Next | review passes -> 12+ testers opt in for 14 days -> apply for production |
