# Creates the presentation server on AWS, and sets up the whole project on it.
#
#   sh tf.sh init      once, and after a long break
#   sh tf.sh plan      shows what would change, and changes nothing
#   sh tf.sh apply     asks first, and then creates the server
#   sh tf.sh destroy   asks first, and then deletes it again

terraform {
  required_version = ">= 1.10"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.75"
    }
  }
}

# Uses the sign-in of AWS CloudShell. There are no keys in these files.
provider "aws" {
  default_tags {
    tags = {
      Project = "agentic-devsecops"
      Made_by = "terraform"
    }
  }
}

variable "my_ip" {
  description = "The public address that PuTTY uses, or a small range such as x.x.x.0/24"
  type        = string
  validation {
    # One address counts as /32. Anything larger than 256 addresses is refused.
    condition = try(
      tonumber(split("/", "${var.my_ip}/32")[1]) >= 24 &&
      cidrsubnet(join("/", slice(split("/", "${var.my_ip}/32"), 0, 2)), 0, 0) != "",
      false
    )
    error_message = "Give one address, such as 203.0.113.7, or a range up to /24"
  }
}

variable "key_name" {
  description = "The name of your key pair in EC2"
  type        = string
}

variable "instance_type" {
  description = "The lab with SonarQube and the AI needs 8 GB, and better 16 GB"
  type        = string
  default     = "t3.xlarge"
}

variable "docker_hub_name" {
  description = "Where the ready-made images are"
  type        = string
  default     = "gopagonichaitanya"
}

variable "app_open" {
  description = "Everybody on the internet may open the sample app. Set by: sh tf.sh open"
  type        = bool
  default     = false
}

variable "tools_from" {
  description = "Who may open the agents, Jenkins and SonarQube: one address, or: everyone (SSH too)"
  type        = string
  default     = ""
  validation {
    condition     = contains(["", "everyone"], var.tools_from) || can(cidrnetmask("${var.tools_from}/32"))
    error_message = "Give one address, such as 203.0.113.7, or the word everyone"
  }
}

variable "repository" {
  description = "The code for the lab. It must be public, because the server has no sign-in"
  type        = string
  default     = "https://github.com/gchaitanya023-boop/enterprise-itsm.git"
}

variable "branch" {
  description = "tf.sh fills this in: the branch that you use in CloudShell"
  type        = string
  default     = "main"
  validation {
    condition     = can(regex("^[A-Za-z0-9][A-Za-z0-9._/-]*$", var.branch))
    error_message = "This is not the name of a branch"
  }
}

# The newest Ubuntu 24.04, from Canonical itself.
data "aws_ami" "ubuntu" {
  most_recent = true
  owners      = ["099720109477"]
  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*"]
  }
}

locals {
  # The company network can change the last number, so a small range is allowed too.
  laptop = cidrsubnet(join("/", slice(split("/", "${var.my_ip}/32"), 0, 2)), 0, 0)
}

# The web pages are not open to anyone. Only SSH is, and only for this address.
resource "aws_security_group" "server" {
  name_prefix = "agentic-devsecops-"
  description = "SSH from one laptop only"

  ingress {
    description = "PuTTY and its tunnels"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = [var.tools_from == "everyone" ? "0.0.0.0/0" : local.laptop]
  }

  # public.sh answers on these ports, and every page has a login.
  dynamic "ingress" {
    for_each = var.app_open ? ["app"] : []
    content {
      description = "The sample app, for everybody"
      from_port   = 3000
      to_port     = 3000
      protocol    = "tcp"
      cidr_blocks = ["0.0.0.0/0"]
    }
  }

  dynamic "ingress" {
    for_each = {
      for name, port in { agents = 8200, jenkins = 8090, sonarqube = 9000 } :
      name => port if var.tools_from != ""
    }
    content {
      description = "Behind a login: ${ingress.key}"
      from_port   = ingress.value
      to_port     = ingress.value
      protocol    = "tcp"
      cidr_blocks = [var.tools_from == "everyone" ? "0.0.0.0/0" : "${var.tools_from}/32"]
    }
  }

  egress {
    description = "Ubuntu updates"
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    description = "Docker images and K3s"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_instance" "server" {
  #checkov:skip=CKV_AWS_126:Detailed monitoring costs extra, and this server lives for a day
  #checkov:skip=CKV2_AWS_41:The server never uses AWS services, so it gets no rights at all
  ami                    = data.aws_ami.ubuntu.id
  instance_type          = var.instance_type
  key_name               = var.key_name
  vpc_security_group_ids = [aws_security_group.server.id]
  ebs_optimized          = true

  root_block_device {
    volume_size = 60
    volume_type = "gp3"
    encrypted   = true
  }

  metadata_options {
    http_endpoint = "enabled"
    http_tokens   = "required"
  }

  # Runs once, when the server starts for the first time. The output goes to a file
  # that only root can read, because it shows the new password.
  user_data = <<-SCRIPT
    #!/bin/sh
    set -eu
    export HOME=/root
    cd /root
    umask 077
    exec >/root/setup.log 2>&1
    apt-get update
    apt-get install -y docker.io docker-compose-v2 git
    docker run --rm ${var.docker_hub_name}/devsecops-agents:demo tar -c deploy | tar -x
    sh deploy/setup.sh ${var.docker_hub_name}
    sh deploy/kubernetes.sh || echo "Kubernetes did not start. The lab goes on"
    # The scanners run as other users, so they must be able to read the code.
    umask 022
    GIT_TERMINAL_PROMPT=0 git clone --branch ${var.branch} ${var.repository} /opt/lab
    sh /opt/lab/agents/deploy/lab.sh >/root/lab.log 2>&1
  SCRIPT

  tags = {
    Name = "agentic-devsecops"
  }

  # A newer Ubuntu image or script must not touch a server that is in use.
  lifecycle {
    ignore_changes = [ami, user_data]
  }
}

output "putty_host_name" {
  value = "ubuntu@${aws_instance.server.public_ip}"
}

output "next_step" {
  value = "Connect with PuTTY, and follow the setup: sudo tail -F /root/setup.log /root/lab.log"
}
