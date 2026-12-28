# Watches the server with Amazon CloudWatch. AWS measures these values from outside,
# every 5 minutes, so the server needs no extra program and no rights.

data "aws_region" "current" {}

locals {
  region = data.aws_region.current.region
  server = ["InstanceId", aws_instance.server.id]
}

resource "aws_cloudwatch_metric_alarm" "busy" {
  alarm_name          = "agentic-devsecops-busy"
  alarm_description   = "The processor was over 70% busy for 5 minutes"
  namespace           = "AWS/EC2"
  metric_name         = "CPUUtilization"
  dimensions          = { InstanceId = aws_instance.server.id }
  statistic           = "Average"
  period              = 300
  evaluation_periods  = 1
  comparison_operator = "GreaterThanThreshold"
  threshold           = 70
}

resource "aws_cloudwatch_metric_alarm" "broken" {
  alarm_name          = "agentic-devsecops-broken"
  alarm_description   = "AWS cannot reach the server"
  namespace           = "AWS/EC2"
  metric_name         = "StatusCheckFailed"
  dimensions          = { InstanceId = aws_instance.server.id }
  statistic           = "Maximum"
  period              = 300
  evaluation_periods  = 1
  comparison_operator = "GreaterThanThreshold"
  threshold           = 0
}

resource "aws_cloudwatch_dashboard" "server" {
  dashboard_name = "agentic-devsecops"
  dashboard_body = jsonencode({
    widgets = concat(
      [{
        type   = "alarm"
        x      = 0
        y      = 0
        width  = 24
        height = 3
        properties = {
          title = "Alarms"
          alarms = [
            aws_cloudwatch_metric_alarm.busy.arn,
            aws_cloudwatch_metric_alarm.broken.arn,
          ]
        }
      }],
      [for number, chart in [
        { title = "Processor (%)", metrics = ["CPUUtilization"], stat = "Average" },
        { title = "Network (bytes)", metrics = ["NetworkIn", "NetworkOut"], stat = "Sum" },
        { title = "Disk (bytes)", metrics = ["EBSReadBytes", "EBSWriteBytes"], stat = "Sum" },
        { title = "Failed health checks", metrics = ["StatusCheckFailed"], stat = "Maximum" },
        ] : {
        type   = "metric"
        x      = number % 2 * 12
        y      = 3 + floor(number / 2) * 6
        width  = 12
        height = 6
        properties = {
          title   = chart.title
          region  = local.region
          view    = "timeSeries"
          period  = 300
          stat    = chart.stat
          metrics = [for name in chart.metrics : concat(["AWS/EC2", name], local.server)]
        }
      }],
    )
  })
}

output "cloudwatch" {
  value = "https://${local.region}.console.aws.amazon.com/cloudwatch/home?region=${local.region}#dashboards/dashboard/${aws_cloudwatch_dashboard.server.dashboard_name}"
}
