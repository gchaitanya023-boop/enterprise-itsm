#!/bin/sh
# Runs Terraform in AWS CloudShell. The first time, it installs Terraform and asks for
# the two settings.
#
#   sh tf.sh init | plan | apply | destroy
#   sh tf.sh ip ADDRESS     remembers the address that PuTTY really uses
#   sh tf.sh open ADDRESS   opens the app for all, and the tools for one address
#   sh tf.sh open everyone  opens all of them and SSH for all. Run public.sh first
#   sh tf.sh close          closes them again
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

# Your settings stay in the home folder, so a new copy of the project finds them again.
settings="$HOME/lab.tfvars"
if [ -f terraform.tfvars ] && [ ! -L terraform.tfvars ]; then
    mv terraform.tfvars "$settings"
fi

if [ "${1:-}" = ip ]; then
    new=$(printf '%s' "${2:-}" | grep -Ex '([0-9]{1,3}\.){3}[0-9]{1,3}') || {
        echo "Give the first number that this shows in PuTTY: echo \$SSH_CLIENT"
        echo "For example: sh tf.sh ip 203.0.113.7"
        exit 1
    }
    [ -f "$settings" ] || { echo "Run this first: sh tf.sh init" && exit 1; }
    sed -i '/^my_ip/d' "$settings"
    printf 'my_ip    = "%s.0/24"\n' "${new%.*}" >>"$settings"
    echo "Saved. It is used from the next: sh tf.sh apply"
    exit 0
fi

if [ "${1:-}" = open ] || [ "${1:-}" = close ]; then
    [ -f "$settings" ] || { echo "Run this first: sh tf.sh init" && exit 1; }
    if [ "$1" = open ]; then
        new=$(printf '%s' "${2:-}" | grep -Ex 'everyone|([0-9]{1,3}\.){3}[0-9]{1,3}' | grep -v '^0\.') || {
            echo "Give the one address that may open the agents, Jenkins and SonarQube:"
            echo "open https://checkip.amazonaws.com there. For example: sh tf.sh open 203.0.113.7"
            echo "For all addresses: sh tf.sh open everyone"
            exit 1
        }
    fi
    sed -i -e '/^app_open/d' -e '/^tools_from/d' "$settings"
    if [ "$1" = open ]; then
        printf 'app_open = true\ntools_from = "%s"\n' "$new" >>"$settings"
    fi
    echo "Saved. It is used from the next: sh tf.sh apply"
    exit 0
fi

if [ ! -f "$settings" ]; then
    echo "On the company laptop, open https://checkip.amazonaws.com in the browser."
    echo "If PuTTY cannot connect with it later, use: sh tf.sh ip ADDRESS"
    printf 'The address it shows: '
    read -r ip
    printf 'The name of your key pair in EC2: '
    read -r key
    printf 'my_ip    = "%s"\nkey_name = "%s"\n' "$ip" "$key" >"$settings"
fi
ln -sf "$settings" terraform.tfvars

# The server gets the same branch as the one that is used here.
if branch=$(git branch --show-current 2>/dev/null) && [ -n "$branch" ]; then
    export TF_VAR_branch="$branch"
fi

exec "$program" "$@"
