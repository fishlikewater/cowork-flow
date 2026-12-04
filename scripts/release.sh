#!/bin/sh
set -u

RELEASE_TYPES="major minor patch premajor preminor prepatch prerelease"
TEMPLATE_VERSION_FILE="template/.cowork-flow/.version"
SELF_VERSION_FILE=".cowork-flow/.version"
# Files the release commit carries and the host manifests it stamps. Declared
# here rather than next to their use so --dry-run can report them without
# reaching the mutating section.
GIT_ADD_FILES="package.json package-lock.json $TEMPLATE_VERSION_FILE"
PLUGIN_MANIFEST_FILES="presets/zcode/.zcode-plugin/plugin.json presets/qoder/.qoder-plugin/plugin.json presets/codex/.codex-plugin/plugin.json presets/claude-code/.claude-plugin/plugin.json presets/kimi-code/.kimi-plugin/plugin.json"

usage() {
  echo "Usage: scripts/release.sh [release-type|--version <version>] [--no-publish] [--dry-run]" >&2
  echo "  release-type    one of: $RELEASE_TYPES (default: patch)" >&2
  echo "  --version <v>   publish exactly <v> instead of bumping" >&2
  echo "  --no-publish    commit, tag and push the release without running npm publish" >&2
  echo "                  (the pushed tag hands publishing to GitHub Actions)" >&2
  echo "  --dry-run       run the whole pre-flight, then stop before the version bump" >&2
  echo "                  (source:refresh and sync --force still run for real; no" >&2
  echo "                  version file, commit, tag or publish is touched)" >&2
}

EXACT_VERSION=""
RELEASE_TYPE="patch"
NO_PUBLISH=0
DRY_RUN=0
# release-type and --version are mutually exclusive and at most one may appear;
# --no-publish and --dry-run are repeatable flags and may be given anywhere on
# the line.
TARGET_SET=0

while [ "$#" -gt 0 ]; do
  case "$1" in
    --no-publish)
      NO_PUBLISH=1
      shift
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    --version)
      [ "$#" -ge 2 ] || {
        echo "Expected --version to be followed by exactly one version" >&2
        usage
        exit 1
      }
      [ "$TARGET_SET" -eq 0 ] || {
        echo "Expected at most one release type or --version, received: $*" >&2
        usage
        exit 1
      }
      EXACT_VERSION="$2"
      TARGET_SET=1
      shift 2
      ;;
    major|minor|patch|premajor|preminor|prepatch|prerelease)
      [ "$TARGET_SET" -eq 0 ] || {
        echo "Expected at most one release type or --version, received: $*" >&2
        usage
        exit 1
      }
      RELEASE_TYPE="$1"
      TARGET_SET=1
      shift
      ;;
    *)
      echo "Unsupported release type: $1" >&2
      usage
      exit 1
      ;;
  esac
done

if [ -n "$EXACT_VERSION" ]; then
  printf '%s' "$EXACT_VERSION" | grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+([-.+][0-9A-Za-z][0-9A-Za-z.-]*)?$' || {
    echo "Invalid version: $EXACT_VERSION" >&2
    usage
    exit 1
  }
fi

run_step() {
  echo "> $*"
  "$@"
}

require_clean_worktree() {
  RELEASE_STATUS=$(git status --porcelain --untracked-files=all) || {
    echo "error: unable to inspect the Git worktree" >&2
    exit 1
  }
  if [ -n "$RELEASE_STATUS" ]; then
    echo "error: release requires a clean Git worktree and index" >&2
    printf '%s\n' "$RELEASE_STATUS" >&2
    echo "commit or stash the listed changes before releasing" >&2
    exit 1
  fi
}

verify_release_provenance() {
  RELEASE_HEAD=$(git rev-parse HEAD) || exit $?
  RELEASE_TAG_COMMIT=$(git rev-parse "refs/tags/v${PACKAGE_VERSION}^{commit}") || {
    echo "error: release tag v${PACKAGE_VERSION} does not resolve to a commit" >&2
    exit 1
  }
  if [ "$RELEASE_HEAD" != "$RELEASE_TAG_COMMIT" ]; then
    echo "error: release tag v${PACKAGE_VERSION} does not point at the release commit" >&2
    exit 1
  fi
  RELEASE_STATUS=$(git status --porcelain --untracked-files=all) || exit $?
  if [ -n "$RELEASE_STATUS" ]; then
    echo "error: release commit left a dirty Git worktree or index" >&2
    printf '%s\n' "$RELEASE_STATUS" >&2
    exit 1
  fi
}

# A release script mutates the checkout before it reaches the version bump.
# Refuse an already modified checkout up front so source refresh and sync cannot
# overwrite or silently absorb local work.
require_clean_worktree

# The self-instance must agree with template/ before the refresh below rewrites
# it: source:refresh overwrites the live copies, so work that only ever landed
# in .cowork-flow/ or the Skill replicas would be silently discarded here and
# the release would ship the template's version instead. The worktree is clean
# at this point, so drift can only mean "committed template/ changes not yet
# refreshed" or "edits made to the live copies".
run_step node scripts/release-gates.js || {
  printf '%s\n' \
    "error: self-instance drift blocked the release before source:refresh could rewrite it." \
    "hint: the drift list above names the live-copy files that differ from template/." \
    "hint: if they carry work you meant to keep, port it into template/ first —" \
    "      source:refresh overwrites the live copies and would discard it." \
    "hint: if they are only stale (template/ moved ahead), run 'npm run source:refresh' and retry." \
    "hint: self-instance-asset-drift means a live asset copy (.claude/**, .codex/**, skills)" \
    "      differs from its source; run 'node bin/cowork-flow.js project sync .' to adopt the" \
    "      source, or port the copy's work into the source first if it must be kept." \
    >&2
  exit 1
}

# Live Skill replicas (.agents/skills, .claude/skills) are gitignored and
# drift from template/skills across checkouts. The full test gate loads every
# replica and fails on any conflict, so refresh them before running it.
run_step npm run source:refresh || exit $?

# Uncommitted AGENTS.md edits must not be silently clobbered below.
if ! git diff --quiet -- AGENTS.md; then
  echo "error: AGENTS.md has uncommitted changes; commit or stash first" >&2
  exit 1
fi

# This repository is its own instance: mirror template/ into .cowork-flow so
# the released package ships what this repo actually runs. sync --force
# overwrites AGENTS.md customization slots (项目名称/技术栈) that the template
# does not carry — restore them from HEAD instead of releasing the template
# defaults.
run_step node bin/cowork-flow.js sync --force || exit $?
if ! git diff --quiet -- AGENTS.md; then
  git checkout -- AGENTS.md
  echo "note: sync --force overwrote AGENTS.md customization; restored from HEAD" >&2
fi

# CI owns the full verification matrix: the publish workflow gates npm on a
# green CI run of the exact release commit, so the local pre-flight only
# proves what only a local checkout knows — self-instance drift, mirror
# hygiene, packaging composition, and the fast smoke suites. The full suites
# take ~20 minutes locally (the same pytest suite is ~7x slower on Windows
# than CI Linux) and grow with the test count; CI runs them in parallel.
# For a full local proof before releasing, run `npm run release:check`.
run_step npm run pack:check || exit $?
run_step npm run test:fast || exit $?
run_step npm run test:template || exit $?

# Everything above is the real pre-flight; everything below mutates the tree,
# so --dry-run stops here. The CHANGELOG gate cannot run before the bump (the
# target version does not exist until npm computes it), so it is reported as
# not-yet-checked rather than silently skipped.
if [ "$DRY_RUN" -eq 1 ]; then
  # Mirror the staging rule below: a shipped manifest that exists is appended to
  # GIT_ADD_FILES, so a dry run that only echoed the base list would understate
  # what the release commit carries.
  WOULD_STAGE="$GIT_ADD_FILES"
  for MANIFEST in $PLUGIN_MANIFEST_FILES; do
    if [ -f "$MANIFEST" ]; then
      WOULD_STAGE="$WOULD_STAGE $MANIFEST"
    fi
  done
  echo "dry run: pre-flight passed, stopping before the version bump"
  echo "  release target : ${EXACT_VERSION:-$RELEASE_TYPE}"
  echo "  would stage    : $WOULD_STAGE"
  if [ -f "$SELF_VERSION_FILE" ]; then
    echo "  would update   : $SELF_VERSION_FILE"
  fi
  echo "  would stamp    : $PLUGIN_MANIFEST_FILES"
  echo "  would commit   : chore(release): <new version>"
  echo "  would tag      : v<new version>"
  if [ "$NO_PUBLISH" -eq 1 ]; then
    echo "  would publish  : no (--no-publish; would push tag for CI)"
  else
    echo "  would publish  : yes (npm publish)"
  fi
  echo "note: the CHANGELOG entry gate runs after the bump, so it was not checked."
  exit 0
fi

if [ -n "$EXACT_VERSION" ]; then
  CURRENT_VERSION=$(node -p "require('./package.json').version") || exit $?
  if [ "$CURRENT_VERSION" != "$EXACT_VERSION" ]; then
    run_step npm version "$EXACT_VERSION" --no-git-tag-version || exit $?
  else
    run_step echo "package.json already at $EXACT_VERSION"
  fi
else
  run_step npm version "$RELEASE_TYPE" --no-git-tag-version || exit $?
fi

PACKAGE_VERSION=$(node -p "require('./package.json').version") || exit $?
printf '%s\n' "$PACKAGE_VERSION" > "$TEMPLATE_VERSION_FILE" || exit $?

# In this repository's own checkout the live runtime is a gitignored mirror of
# template/. sync --force ran before the bump, so its marker would trail by one
# version and doctor's distribution check would report drift until the next
# source:refresh. Keep it in step here; installs without that file skip.
if [ -f "$SELF_VERSION_FILE" ]; then
  printf '%s\n' "$PACKAGE_VERSION" > "$SELF_VERSION_FILE" || exit $?
fi

# The changelog must already carry an entry for the version being released;
# release:check (package tests) enforces the same on the current version.
# Keep a Changelog brackets the version, so the heading is `## [1.2.3] - date`.
grep -q "^## \[${PACKAGE_VERSION}\] " CHANGELOG.md || {
  echo "error: CHANGELOG.md has no entry for version ${PACKAGE_VERSION}" >&2
  echo "note: rename '## [Unreleased]' to '## [${PACKAGE_VERSION}] - $(date +%Y-%m-%d)' and add the version link." >&2
  echo "note: the version bump already ran; undo it before retrying:" >&2
  echo "  git checkout -- $GIT_ADD_FILES" >&2
  echo "  npm run source:refresh   # re-mirrors the gitignored self-instance version marker" >&2
  exit 1
}

# Every host plugin manifest shipped in the package carries the release version:
# an installed payload must agree with the cache directory named after it.
for PLUGIN_MANIFEST_FILE in $PLUGIN_MANIFEST_FILES; do
  if [ -f "$PLUGIN_MANIFEST_FILE" ]; then
    node -e "const fs=require('fs');const p='$PLUGIN_MANIFEST_FILE';const j=JSON.parse(fs.readFileSync(p));j.version='$PACKAGE_VERSION';fs.writeFileSync(p,JSON.stringify(j,null,2)+'\n')" || exit $?
    GIT_ADD_FILES="$GIT_ADD_FILES $PLUGIN_MANIFEST_FILE"
  fi
done

run_step git add $GIT_ADD_FILES || exit $?
echo "> git commit -m \"chore(release): $PACKAGE_VERSION\""
if COMMIT_OUTPUT=$(git commit -m "chore(release): $PACKAGE_VERSION" 2>&1); then
  [ -n "$COMMIT_OUTPUT" ] && printf '%s\n' "$COMMIT_OUTPUT"
else
  COMMIT_RC=$?
  printf '%s\n' "$COMMIT_OUTPUT"
  case "$COMMIT_OUTPUT" in
    *"nothing to commit"*)
      echo "nothing to commit; release files already at $PACKAGE_VERSION, continuing"
      ;;
    *)
      exit "$COMMIT_RC"
      ;;
  esac
fi
if git rev-parse -q --verify "refs/tags/v$PACKAGE_VERSION^{commit}" >/dev/null 2>&1; then
  if [ "$(git rev-parse "refs/tags/v$PACKAGE_VERSION^{commit}")" = "$(git rev-parse HEAD)" ]; then
    echo "tag v$PACKAGE_VERSION already exists at HEAD, continuing"
  else
    echo "error: tag v$PACKAGE_VERSION already exists at a different commit" >&2
    exit 1
  fi
else
  run_step git tag "v$PACKAGE_VERSION" || exit $?
fi

verify_release_provenance || exit $?

if [ "$NO_PUBLISH" -eq 1 ]; then
  echo "> npm publish skipped (--no-publish)"
  run_step git push || exit $?
  run_step git push origin "v$PACKAGE_VERSION" || exit $?
  echo "note: tag v$PACKAGE_VERSION pushed; npm publish is handled by GitHub Actions"
else
  run_step npm publish || exit $?
fi
