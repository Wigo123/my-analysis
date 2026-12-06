"""Install the modern and reviewed v2 career routes in a fresh project clone."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = "Wigo123/my-analysis"
RELEASE = "poss-play-reproduction-v1"
ARCHIVE_HASH = "5971ec002b9d7b3e99358ed28b0518e7f384549db53075efc273cc57f7dacdf1"
INDEX_HASH = "180fb2e86215a66ee3ee6c97d632cf4e133a7eac9621910dc9b4d5810220111e"
REVIEW_HASH = "b9d71646be62c6f6417dda27bfd5f3ee88f8ecde47623eb2342e5f74de7065c2"
SCOPE_POLICY_HASH = "2d8637955356c0a7852e70850312e3e5f59b2c0997b0791105d821ca47a0d36e"
REVISION = "da9227e1f42baf74561324290dbf1ad2e3c00edd"
SOURCE = f"salimt/football-datasets/{REVISION}/datalake/transfermarkt"
SUPPLEMENTS = (
    ("profiles", "player_profiles", f"https://raw.githubusercontent.com/{SOURCE}",
     26380409, "7ef9afbacf97577d099f21a0ef0ea0d46381bd4806a119f095b9562762a20096"),
    ("performances", "player_performances", f"https://media.githubusercontent.com/media/{SOURCE}",
     157647289, "21eda6556654478fe986de8972d3b94aea6551ebcd74d5eb153b65edb53d132b"),
)
REVIEW_FILES = (
    "historical_scope36_verification.json",
    "career_v2_catalog.json",
    "career_v2_reviewed_sources.json",
)
BUILT_FILES = (
    "historical_scope36.sqlite", "historical_scope36_manifest.json",
    "senior_nations.sqlite", "senior_nation_manifest.json", "senior_nation_reviews.json",
)
RUNTIME_SOURCE = (
    "src/03_club_intersection.py", "src/10_historical_small_group.py",
    "src/12_ask_career.py", "src/16_nation_intersection.py", "src/24_ask_career_v2.py",
    "eligibility_policy.json", "historical_scope36_policy.json", "senior_nation_policy.json",
)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def require_hash(path, expected):
    if not path.is_file() or sha(path) != expected:
        raise RuntimeError(f"Missing file or checksum mismatch: {path.name}")


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def release_assets(downloads):
    assets = {"archive.zip": ARCHIVE_HASH, "modern-index.zip": INDEX_HASH,
              "reviewed-v2-evidence.zip": REVIEW_HASH}
    for name, expected in assets.items():
        path = downloads / name
        if not path.exists():
            subprocess.run(
                ["gh", "release", "download", RELEASE, "--repo", REPOSITORY,
                 "--pattern", name, "--dir", str(downloads)],
                check=True,
            )
        require_hash(path, expected)


def fetch_supplements(downloads, stage):
    files = []
    for kind, stem, origin, size, expected in SUPPLEMENTS:
        name = f"{stem}.csv"
        url = f"{origin}/{stem}/{name}"
        cached = downloads / name
        if not cached.exists():
            print(f"Downloading pinned {name} from the original publisher.", flush=True)
            raw_request = urllib.request.Request(url, headers={"User-Agent": "PossessionPlayReproduction"})
            with tempfile.TemporaryDirectory(dir=downloads) as temporary:
                pending = Path(temporary) / name
                with urllib.request.urlopen(raw_request, timeout=120) as response, pending.open("wb") as target:
                    remaining = size
                    while block := response.read(1024 * 1024):
                        remaining -= len(block)
                        if remaining < 0:
                            raise RuntimeError(f"Download exceeded expected size: {name}")
                        target.write(block)
                require_hash(pending, expected)
                pending.replace(cached)
        require_hash(cached, expected)
        relative = Path("data/raw/historical") / REVISION / name
        destination = stage / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(cached, destination)
        files.append({
            "kind": kind, "repo": "salimt/football-datasets", "revision": REVISION,
            "local_path": relative.as_posix(), "download_url": url,
            "bytes": size, "sha256": expected,
        })
    return files


def extract_member(archive, name, destination):
    with ZipFile(archive) as zipped, zipped.open(name) as source, destination.open("wb") as target:
        shutil.copyfileobj(source, target)


def run_builder(stage, name):
    print(f"Running {name} in the setup workspace.", flush=True)
    subprocess.run(
        [sys.executable, "-B", "-X", "utf8", f"src/{name}"],
        cwd=stage, check=True,
    )


def install(downloads):
    derived = ROOT / "data/derived"
    if (derived / "evaluation_v2_preparation_receipt.json").exists():
        raise RuntimeError("Use a fresh clone. This folder contains the original frozen evaluation.")
    if (derived / "career_v2_manifest.json").exists():
        raise RuntimeError("This checkout already has a v2 installation. Use a fresh clone to rebuild.")
    normalized_policy = (ROOT / "historical_scope36_policy.json").read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(normalized_policy).hexdigest() != SCOPE_POLICY_HASH:
        raise RuntimeError("The historical club policy differs from the reviewed scope.")

    downloads.mkdir(parents=True, exist_ok=True)
    release_assets(downloads)
    workspace = ROOT / "work"
    workspace.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="v2-setup-", dir=workspace) as temp:
        stage = Path(temp)
        for folder in ("data/raw", "data/derived", "src", "results", "work"):
            (stage / folder).mkdir(parents=True, exist_ok=True)
        for policy in ("historical_scope36_policy.json", "senior_nation_policy.json"):
            shutil.copyfile(ROOT / policy, stage / policy)
        for name in (
            "01_validate_inputs.py", "05_import_historical.py",
            "09_expand_historical.py", "15_build_senior_nations.py",
        ):
            shutil.copyfile(ROOT / "src" / name, stage / "src" / name)

        stage_derived = stage / "data/derived"
        raw_archive = ROOT / "data/raw/archive.zip"
        if raw_archive.exists():
            require_hash(raw_archive, ARCHIVE_HASH)
        shutil.copyfile(downloads / "archive.zip", stage / "data/raw/archive.zip")
        for name in ("career_index.sqlite", "input_manifest.json"):
            extract_member(downloads / "modern-index.zip", f"data/derived/{name}", stage / name)
        supplemental_files = fetch_supplements(downloads, stage)
        write_json(stage_derived / "historical_source_manifest.json", {
            "revision": REVISION, "original_archive_sha256": ARCHIVE_HASH, "files": supplemental_files,
        })
        for name in REVIEW_FILES:
            extract_member(downloads / "reviewed-v2-evidence.zip", name, stage_derived / name)
        review_path = stage_derived / "historical_scope36_verification.json"
        historical_review = json.loads(review_path.read_text(encoding="utf-8"))
        if historical_review["source_sha256"] != {row["kind"]: row["sha256"] for row in supplemental_files}:
            raise RuntimeError("Reviewed evidence is pinned to different supplemental inputs.")
        if historical_review["revision"] != REVISION:
            raise RuntimeError("Reviewed evidence revision mismatch.")
        historical_review["policy_sha256"] = sha(stage / "historical_scope36_policy.json")
        write_json(review_path, historical_review)

        run_builder(stage, "01_validate_inputs.py")
        run_builder(stage, "09_expand_historical.py")
        run_builder(stage, "15_build_senior_nations.py")

        derived.mkdir(parents=True, exist_ok=True)
        raw_archive.parent.mkdir(parents=True, exist_ok=True)
        if not raw_archive.exists():
            shutil.copyfile(downloads / "archive.zip", raw_archive)
        for name in ("career_index.sqlite", "input_manifest.json"):
            shutil.copyfile(stage / name, derived / name)
        for name in REVIEW_FILES + BUILT_FILES:
            shutil.copyfile(stage_derived / name, derived / name)

    watched = (*RUNTIME_SOURCE, "data/derived/input_manifest.json",
               "data/derived/historical_scope36_verification.json",
               *(f"data/derived/{name}" for name in BUILT_FILES))
    write_json(derived / "career_v2_manifest.json", {
        "version": "reviewed-career-supplement-v2",
        "installation": "GitHub reproduction from pinned inputs and original reviewed conditions",
        "catalog_sha256": sha(derived / "career_v2_catalog.json"),
        "source_review_sha256": sha(derived / "career_v2_reviewed_sources.json"),
        "frozen_file_sha256": {name: sha(ROOT / name) for name in watched},
    })
    print("Modern, historical and senior-national-team query routes are installed.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--downloads", type=Path, default=ROOT / "work/reproduction-downloads")
    try:
        install(parser.parse_args().downloads.resolve())
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Setup failed: {error}\n")
