resource "aws_lb" "this" {
  name               = var.project_name
  load_balancer_type = "application"
  internal           = false
  security_groups    = [aws_security_group.alb.id]
  subnets            = data.aws_subnets.default.ids
}

resource "aws_lb_target_group" "app" {
  name        = var.project_name
  port        = 8080
  protocol    = "HTTP"
  vpc_id      = data.aws_vpc.default.id
  target_type = "ip"

  health_check {
    path                = "/healthz"
    matcher             = "200"
    interval            = 30
    timeout             = 5
    healthy_threshold   = 2
    unhealthy_threshold = 3
  }

  deregistration_delay = 15
}

resource "aws_lb_listener" "http" {
  load_balancer_arn = aws_lb.this.arn
  port              = 80
  protocol          = "HTTP"

  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.app.arn
  }
}

# ── Optional HTTPS ──────────────────────────────────────────────────────────
# Bring a domain, request an ACM cert for it, then add:
#
#   resource "aws_lb_listener" "https" {
#     load_balancer_arn = aws_lb.this.arn
#     port              = 443
#     protocol          = "HTTPS"
#     ssl_policy        = "ELBSecurityPolicy-TLS13-1-2-2021-06"
#     certificate_arn   = aws_acm_certificate.cert.arn
#     default_action {
#       type             = "forward"
#       target_group_arn = aws_lb_target_group.app.arn
#     }
#   }
#
# and redirect :80 -> :443. See DEPLOY.md.
