#!/bin/sh
# Runs Terraform in AWS CloudShell. The first time, it installs Terraform and asks for
# the two settings.
#
#   sh tf.sh init | plan | apply | destroy
set -eu

version=1.17.3
cd "$(dirname "$0")"

# CloudShell keeps only 1 GB, and the AWS plugin is large. So that one goes to /tmp.
export TF_DATA_DIR=/tmp/terraform-data
export CHECKPOINT_DISABLE=1
program="$HOME/.local/terraform-$version/terraform"

if [ ! -x "$program" ]; then
    echo "Installing Terraform $version..."
    site="https://releases.hashicorp.com/terraform/$version"
    file="terraform_${version}_linux_amd64.zip"
    work=$(mktemp -d)
    curl -fsSL "$site/$file" -o "$work/$file"
    curl -fsSL "$site/terraform_${version}_SHA256SUMS" -o "$work/sums"
    # Stops here if the download is broken or was changed.
    (cd "$work" && grep " $file\$" sums | sha256sum -c -)
    mkdir -p "$(dirname "$program")"
    unzip -q -o "$work/$file" terraform -d "$(dirname "$program")"
fi

if [ ! -f terraform.tfvars ]; then
    echo "On the company laptop, open https://checkip.amazonaws.com in the browser."
    printf 'The address it shows: '
    read -r ip
    printf 'The name of your key pair in EC2: '
    read -r key
    printf 'my_ip    = "%s"\nkey_name = "%s"\n' "$ip" "$key" >terraform.tfvars
fi

# The server gets the same branch as the one that is used here.
if branch=$(git branch --show-current 2>/dev/null) && [ -n "$branch" ]; then
    export TF_VAR_branch="$branch"
fi

exec "$program" "$@"
