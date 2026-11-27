#!/usr/bin/env python3
"""Push a new app's store listing, graphics and first .aab to Google Play with the API.

    python first_publish.py <app>                 # check everything, then upload listing + .aab
    python first_publish.py <app> --check         # only check, upload nothing
    python first_publish.py <app> --track internal
    python first_publish.py <app> --skip-aab      # listing and graphics only

Reads <app path>/play-store/listing.json (see the TaskWise one for the format) and
<PREFIX>_AAB_PATH / <PREFIX>_PACKAGE_NAME from .env. The app must already exist in Play Console
(the API cannot create apps). See how-to-publish-app-to-play-store-first-time-using-api.md.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import app as pipeline
from app import PipelineError, posix

LIMITS = {"title": 30, "shortDescription": 80, "fullDescription": 4000}
MIN_SCREENSHOTS, MAX_SCREENSHOTS = 2, 8


def load_listing(app: pipeline.App) -> tuple[dict, Path]:
    folder = app.root / "play-store"
    file = folder / "listing.json"
    if not file.is_file():
        raise PipelineError(f"{posix(file)} not found. Create it first (see the guide).")
    return json.loads(file.read_text(encoding="utf-8")), folder


def wear_screenshots(listing: dict, folder: Path) -> list[Path]:
    name = listing["images"].get("wearScreenshots")
    return sorted((folder / name).glob("*.png")) if name else []


def check(app: pipeline.App, listing: dict, folder: Path, skip_aab: bool) -> tuple[list[str], list[Path]]:
    from PIL import Image

    problems: list[str] = []
    for lang, texts in listing["listings"].items():
        for key, limit in LIMITS.items():
            value = texts.get(key, "")
            if not value:
                problems.append(f"{lang}.{key} is empty")
            elif len(value) > limit:
                problems.append(f"{lang}.{key} is {len(value)} chars (max {limit})")
            else:
                print(f"  ✅ {lang}.{key}: {len(value)}/{limit} chars")

    images = listing["images"]
    icon = folder / images["icon"]
    if not icon.is_file() or Image.open(icon).size != (512, 512):
        problems.append(f"icon must be a 512x512 PNG: {posix(icon)}")
    else:
        print("  ✅ icon 512x512")
    feature = folder / images["featureGraphic"]
    if not feature.is_file() or Image.open(feature).size != (1024, 500):
        problems.append(f"feature graphic must be 1024x500: {posix(feature)}")
    else:
        print("  ✅ feature graphic 1024x500")

    shots = sorted((folder / images["phoneScreenshots"]).glob("*.png"))
    if not MIN_SCREENSHOTS <= len(shots) <= MAX_SCREENSHOTS:
        problems.append(f"need {MIN_SCREENSHOTS}-{MAX_SCREENSHOTS} phone screenshots, found {len(shots)}")
    bad = []
    for shot in shots:
        w, h = Image.open(shot).size
        if not (320 <= min(w, h) and max(w, h) <= 3840 and max(w, h) <= 2 * min(w, h)):
            bad.append(f"{shot.name} is {w}x{h}: sides 320-3840 px, long side at most 2x the short side")
    problems += bad
    if shots and not bad:
        print(f"  ✅ {len(shots)} phone screenshots")

    # Wear OS listings (phone + watch apps on one listing): square screenshots, at least 384 px.
    wear = wear_screenshots(listing, folder)
    if images.get("wearScreenshots"):
        if not 1 <= len(wear) <= MAX_SCREENSHOTS:
            problems.append(f"need 1-{MAX_SCREENSHOTS} Wear OS screenshots, found {len(wear)}")
        wear_bad = [f"{s.name} is {w}x{h}: Wear OS screenshots must be square, at least 384 px"
                    for s in wear for w, h in [Image.open(s).size] if w != h or w < 384]
        problems += wear_bad
        if wear and not wear_bad:
            print(f"  ✅ {len(wear)} Wear OS screenshots")

    package = pipeline.env_var(app.env_names["package_name"])
    if package != listing["package"]:
        problems.append(f"{app.env_names['package_name']}={package!r} but listing.json says {listing['package']!r}")
    if not skip_aab:
        aab = pipeline.configured_aab(app)
        found = pipeline.verify_package(app, aab)
        if found != listing["package"]:
            problems.append(f"{aab.name} package is {found}, expected {listing['package']}")
        else:
            print(f"  ✅ {posix(aab)} is {found}")
    return problems, shots


def publish(app: pipeline.App, listing: dict, folder: Path, shots: list[Path], track: str, skip_aab: bool) -> None:
    from google.oauth2 import service_account
    from google_auth_httplib2 import AuthorizedHttp
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload, build_http

    key_file, email = pipeline.play_service_account()
    print(f"Account     {email}")
    package = listing["package"]
    credentials = service_account.Credentials.from_service_account_file(str(key_file), scopes=[pipeline.PLAY_SCOPE])
    http = build_http()
    http.timeout = pipeline.PLAY_HTTP_TIMEOUT_SECONDS
    edits = build("androidpublisher", "v3", http=AuthorizedHttp(credentials, http=http), cache_discovery=False).edits()

    try:
        edit_id = edits.insert(packageName=package, body={}).execute()["id"]
    except HttpError as err:
        msg = pipeline.describe_play_error(err)
        if "Package not found" in msg:
            raise PipelineError(f"{package} does not exist in Play Console yet. Create the app there first "
                                "(guide step 'Create the app in Play Console'), then run this again.")
        raise PipelineError(msg)

    ok = False
    try:
        pipeline.info("Store details (language, contact)")
        edits.details().update(packageName=package, editId=edit_id, body={
            "defaultLanguage": listing["defaultLanguage"],
            "contactEmail": listing["contactEmail"],
            "contactWebsite": listing.get("contactWebsite", ""),
        }).execute(num_retries=3)

        for lang, texts in listing["listings"].items():
            pipeline.info(f"Listing text ({lang})")
            edits.listings().update(packageName=package, editId=edit_id, language=lang, body={
                "language": lang, **{k: texts[k] for k in LIMITS}}).execute(num_retries=3)

            pipeline.info(f"Graphics ({lang})")
            uploads = [("icon", [folder / listing["images"]["icon"]]),
                       ("featureGraphic", [folder / listing["images"]["featureGraphic"]]),
                       ("phoneScreenshots", shots)]
            if listing["images"].get("wearScreenshots"):
                uploads.append(("wearScreenshots", wear_screenshots(listing, folder)))
            for image_type, files in uploads:
                edits.images().deleteall(packageName=package, editId=edit_id, language=lang,
                                         imageType=image_type).execute(num_retries=3)
                for file in files:
                    edits.images().upload(packageName=package, editId=edit_id, language=lang, imageType=image_type,
                                          media_body=MediaFileUpload(str(file), mimetype="image/png")
                                          ).execute(num_retries=3)
                    print(f"  ⬆️  {image_type}: {file.name}")

        status = None
        if not skip_aab:
            aab = pipeline.configured_aab(app)
            pipeline.info(f"Uploading {posix(aab)}")
            media = MediaFileUpload(str(aab), mimetype="application/octet-stream",
                                    chunksize=pipeline.UPLOAD_CHUNK_BYTES, resumable=True)
            request = edits.bundles().upload(packageName=package, editId=edit_id, media_body=media)
            bundle = None
            while bundle is None:
                progress, bundle = request.next_chunk(num_retries=3)
                if progress:
                    print(f"\r  ⬆️  {progress.progress():.0%}", end="", flush=True)
            code = bundle["versionCode"]
            print(f"\r  ✅ versionCode {code} uploaded")

            notes = [{"language": lang, "text": text} for lang, text in listing.get("releaseNotes", {}).items()]
            release = {"name": f"{code}", "versionCodes": [str(code)], "status": "completed", "releaseNotes": notes}
            update = lambda: edits.tracks().update(packageName=package, editId=edit_id, track=track,
                                                    body={"track": track, "releases": [release]}).execute(num_retries=3)
            pipeline.info(f"Release on '{track}'")
            try:
                update()
            except HttpError as err:
                if "draft" not in pipeline.describe_play_error(err).lower():
                    raise
                print("  ⚠️  New (never published) apps only accept draft releases; saving as draft.")
                release["status"] = "draft"
                update()
            status = release["status"]

        pipeline.info("Committing the edit")
        try:
            edits.commit(packageName=package, editId=edit_id).execute(num_retries=3)
        except HttpError as err:
            if "changesNotSentForReview" not in pipeline.describe_play_error(err):
                raise
            edits.commit(packageName=package, editId=edit_id, changesNotSentForReview=True).execute(num_retries=3)
        ok = True
        if status:
            pipeline.record_upload(app, package, code, track, status, aab)
    except HttpError as err:
        raise PipelineError(pipeline.describe_play_error(err))
    finally:
        if not ok:
            try:
                edits.delete(packageName=package, editId=edit_id).execute()
            except Exception:
                pass

    print("\n✅ Listing, graphics" + ("" if skip_aab else f" and release ({status} on '{track}')") + " are in Play Console.")
    if status == "draft":
        print("👉 Finish the App content tasks in Play Console, then open the track's draft release and click "
              "'Next' > 'Save' and send it for review from Publishing overview.")


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("app")
    parser.add_argument("--track", default="production")
    parser.add_argument("--check", action="store_true", help="only run the checks")
    parser.add_argument("--skip-aab", action="store_true", help="upload listing and graphics only")
    args = parser.parse_args(argv)
    try:
        app = pipeline.get_app(pipeline.load_apps(), args.app)
        listing, folder = load_listing(app)
        pipeline.info(f"{app.name}: checking store assets")
        problems, shots = check(app, listing, folder, args.skip_aab)
        if problems:
            print("\n❌ Fix these first:\n  - " + "\n  - ".join(problems))
            return 1
        if args.check:
            print("\n✅ All checks passed.")
            return 0
        publish(app, listing, folder, shots, args.track, args.skip_aab)
        return 0
    except PipelineError as err:
        print(f"\n❌ Error: {err}")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
