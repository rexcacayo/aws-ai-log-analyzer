#!/bin/sh
set -eu

cd "$(dirname "$0")/.."
validation_dir=$(mktemp -d)
trap 'rm -rf "$validation_dir"' EXIT

find terraform -type d -name '.terraform' -prune -o \
    -type f \( -name '*.tf' -o -name '.terraform.lock.hcl' \) -print |
while IFS= read -r source; do
    mkdir -p "$validation_dir/$(dirname "$source")"
    cp "$source" "$validation_dir/$source"
done

for root in terraform/bootstrap terraform/environments/dev terraform/modules/enterprise-runtime; do
    terraform -chdir="$validation_dir/$root" init -backend=false -input=false -no-color
    terraform -chdir="$validation_dir/$root" validate -no-color
done
