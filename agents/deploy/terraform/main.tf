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
  description = "The public address of the laptop that uses PuTTY"
  type        = string
  validation {
    condition     = can(cidrnetmask("${var.my_ip}/32"))
    error_message = "Give one address, such as 203.0.113.7"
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

# The newest Ubuntu 24.04, from Canonical itself.
data "aws_ami" "ubuntu" {
  most_recent = true
  owners      = ["099720109477"]
  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*"]
  }
}

# The web pages are not open to anyone. Only SSH is, and only for one address.
resource "aws_security_group" "server" {
  name_prefix = "agentic-devsecops-"
  description = "SSH from one laptop only"

  ingress {
    description = "PuTTY and its tunnels"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["${var.my_ip}/32"]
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
    apt-get install -y docker.io docker-compose-v2
    docker run --rm ${var.docker_hub_name}/devsecops-agents:demo tar -c deploy | tar -x
    sh deploy/setup.sh ${var.docker_hub_name}
    sh deploy/kubernetes.sh
  SCRIPT

  tags = {
    Name = "agentic-devsecops"
  }

  # A newer Ubuntu image must not replace a server that is in use.
  lifecycle {
    ignore_changes = [ami]
  }
}

output "putty_host_name" {
  value = "ubuntu@${aws_instance.server.public_ip}"
}

output "next_step" {
  value = "Connect with PuTTY, and wait until this ends: cloud-init status --wait"
}
