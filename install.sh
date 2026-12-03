#!/usr/bin/env bash
# Add the self-healing tool to a repo.
#
#   ./install.sh [python|node|java] [path/to/repo]
#
# Leave out the language to detect it. Re-running updates the tool's own files
# (workflow + helper) but keeps your .selfheal/config.yml and rules.md.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
templates="$here/templates"

lang=""
target="."
for arg in "$@"; do
  case "$arg" in
    python|node|java) lang="$arg" ;;
    -h|--help) sed -n '2,8p' "$0"; exit 0 ;;
    *) target="$arg" ;;
  esac
done

[ -d "$target" ] || { echo "No such folder: $target" >&2; exit 1; }
target="$(cd "$target" && pwd)"
[ -d "$target/.git" ] || echo "Warning: $target is not the root of a git repo." >&2

if [ -z "$lang" ]; then
  if [ -f "$target/package.json" ]; then lang=node
  elif [ -f "$target/pom.xml" ] || ls "$target"/build.gradle* >/dev/null 2>&1; then lang=java
  elif [ -f "$target/requirements.txt" ] || [ -f "$target/pyproject.toml" ] || [ -f "$target/setup.py" ]; then lang=python
  else
    echo "Could not detect the language. Run: ./install.sh python|node|java $target" >&2
    exit 1
  fi
  echo "Detected language: $lang"
fi

mkdir -p "$target/.selfheal" "$target/.github/workflows"

# Tool-owned files: always replaced, so re-running upgrades them.
cp "$templates/common/.selfheal/selfheal.py" "$target/.selfheal/selfheal.py"
cp "$templates/common/.github/workflows/self-heal.yml" "$target/.github/workflows/self-heal.yml"

# User-owned files: only written the first time.
set_key() {  # set_key file key value
  python3 - "$1" "$2" "$3" <<'EOF'
import re, sys
path, key, value = sys.argv[1:]
text = open(path).read()
text = re.sub(rf"^{key}:.*$", f"{key}: {value}", text, count=1, flags=re.M)
open(path, "w").write(text)
EOF
}

config="$target/.selfheal/config.yml"
if [ -f "$config" ]; then
  echo "Kept existing .selfheal/config.yml"
else
  cp "$templates/$lang/.selfheal/config.yml" "$config"
  case "$lang" in
    python)
      if [ -f "$target/requirements-dev.txt" ]; then set_key "$config" install_command "pip install -r requirements-dev.txt"
      elif [ -f "$target/requirements.txt" ]; then :
      else set_key "$config" install_command "pip install -e . pytest"
      fi ;;
    node)
      if [ -f "$target/pnpm-lock.yaml" ]; then
        set_key "$config" install_command "corepack enable && pnpm install --frozen-lockfile"
        set_key "$config" test_command "pnpm test"
      elif [ -f "$target/yarn.lock" ]; then
        set_key "$config" install_command "corepack enable && yarn install --frozen-lockfile"
        set_key "$config" test_command "yarn test"
      elif [ ! -f "$target/package-lock.json" ]; then
        set_key "$config" install_command "npm install"
      fi ;;
    java)
      if [ ! -f "$target/pom.xml" ] && [ -f "$target/gradlew" ]; then
        set_key "$config" test_command "./gradlew test"
      fi ;;
  esac
  echo "Created .selfheal/config.yml"
fi

if [ -f "$target/.selfheal/rules.md" ]; then
  echo "Kept existing .selfheal/rules.md"
else
  cp "$templates/$lang/.selfheal/rules.md" "$target/.selfheal/rules.md"
  echo "Created .selfheal/rules.md"
fi

# Keep agent leftovers and build output out of fix commits.
marker="# self-heal"
if ! grep -qxF "$marker" "$target/.gitignore" 2>/dev/null; then
  {
    [ -s "$target/.gitignore" ] && [ -n "$(tail -c1 "$target/.gitignore")" ] && echo
    echo "$marker"
    printf '%s\n' .gemini/ gemini-artifacts/ 'gha-creds-*.json' __pycache__/ .pytest_cache/ .venv/ \
      node_modules/ coverage/ target/ build/ .gradle/
  } >> "$target/.gitignore"
  echo "Updated .gitignore"
fi

cat <<EOF

Installed the self-healing tool ($lang) in $target:
  .github/workflows/self-heal.yml
  .selfheal/config.yml   <- check install_command and test_command
  .selfheal/rules.md     <- add notes for the agent
  .selfheal/selfheal.py

Next steps:
  1. Commit and push these files.
  2. In the repo on GitHub, open Settings > Secrets and variables > Actions, and add:
       GEMINI_API_KEY        free key from https://aistudio.google.com/apikey
                             (or ANTHROPIC_API_KEY, and set agent: claude-code in config.yml)
       DISCORD_WEBHOOK_URL   optional, for notifications
  3. Settings > Actions > General > Workflow permissions: choose "Read and write permissions"
     and tick "Allow GitHub Actions to create and approve pull requests".
  4. Try it: Actions > Self-heal > Run workflow, and paste an error and stack trace.
  5. To start fixes automatically from Sentry, point the backend at this repo
     (GITHUB_REPO=owner/name). See backend/README.md.
EOF
