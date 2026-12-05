variable "aws_region" {
  description = "Region for every resource in this stack. The Cognito prefix-domain hostname uses this Region."
  type        = string
  default     = "us-east-1"

  validation {
    condition     = can(regex("^[a-z]{2}-[a-z]+-\\d+$", var.aws_region))
    error_message = "aws_region must look like a commercial partition Region name, for example us-east-1."
  }
}

variable "name_prefix" {
  description = "Prefix for resource names. Change it when more than one copy of this demo is deployed in the same account."
  type        = string
  default     = "m2m-api-ref"

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,30}$", var.name_prefix))
    error_message = "name_prefix must be 3-31 characters, start with a letter, and contain only lowercase letters, digits, and hyphens."
  }
}

variable "cognito_domain_prefix" {
  description = "Prefix for the Cognito hosted domain. A random suffix is appended because prefix domains are unique per Region."
  type        = string
  default     = "m2m-api-ref"

  validation {
    condition = (
      can(regex("^[a-z0-9](?:[a-z0-9-]{0,30}[a-z0-9])?$", var.cognito_domain_prefix))
      && !strcontains(var.cognito_domain_prefix, "aws")
      && !strcontains(var.cognito_domain_prefix, "amazon")
      && !strcontains(var.cognito_domain_prefix, "cognito")
    )
    error_message = "cognito_domain_prefix must be lowercase letters, digits, and hyphens, must not start or end with a hyphen, and must not contain the reserved words aws, amazon, or cognito."
  }
}

variable "stage_name" {
  description = "API Gateway stage name. The sample clients call this stage."
  type        = string
  default     = "demo"

  validation {
    condition     = can(regex("^[A-Za-z0-9_-]+$", var.stage_name))
    error_message = "stage_name may contain letters, digits, underscores, and hyphens."
  }
}

variable "partners" {
  description = <<-EOT
    One app client per partner. grant_type is client_credentials (confidential machine client)
    or authorization_code (public client for a user-delegated app). scopes are read, write, or both.
    authorization_code clients must register at least one callback URL.
  EOT
  type = map(object({
    grant_type           = string
    scopes               = list(string)
    callback_urls        = optional(list(string), [])
    logout_urls          = optional(list(string), [])
    access_token_minutes = optional(number, 60)
    id_token_minutes     = optional(number, 60)
    refresh_token_days   = optional(number, 30)
  }))
  default = {
    northwind-sync = {
      grant_type = "client_credentials"
      scopes     = ["read", "write"]
    }
    contoso-reader = {
      grant_type = "client_credentials"
      scopes     = ["read"]
    }
    fabrikam-portal = {
      grant_type    = "authorization_code"
      scopes        = ["read"]
      callback_urls = ["http://localhost:8080/callback"]
      logout_urls   = ["http://localhost:8080/logout"]
    }
  }

  validation {
    condition = alltrue([
      for name, partner in var.partners :
      can(regex("^[a-z][a-z0-9-]{1,40}$", name))
      && contains(["client_credentials", "authorization_code"], partner.grant_type)
      && length(partner.scopes) > 0
      && length(distinct(partner.scopes)) == length(partner.scopes)
      && alltrue([for scope in partner.scopes : contains(["read", "write"], scope)])
      && (partner.grant_type != "authorization_code" || length(partner.callback_urls) > 0)
      && (partner.grant_type != "client_credentials" || length(partner.callback_urls) == 0)
      && partner.access_token_minutes >= 5
      && partner.access_token_minutes <= 1440
      && partner.id_token_minutes >= 5
      && partner.id_token_minutes <= 1440
      && partner.refresh_token_days >= 1
      && partner.refresh_token_days <= 3650
    ])
    error_message = "Each partner needs a safe name, grant_type client_credentials or authorization_code, distinct read/write scopes, callback URLs only on authorization_code clients, access and ID token lifetimes from 5 to 1440 minutes, and a refresh token lifetime from 1 to 3650 days."
  }
}

variable "enable_pre_token_generation" {
  description = "Attach the sample pre token generation Lambda at event version V3_0. Leave false until you have read the V3 notes in the README. Requires the Essentials or Plus feature plan, which this pool uses."
  type        = bool
  default     = false
}

variable "refresh_token_retry_grace_period_seconds" {
  description = "How long a rotated refresh token remains usable for a retry. Amazon Cognito allows 0 through 60 seconds. The authorization-code client in this stack enables rotation."
  type        = number
  default     = 10

  validation {
    condition     = var.refresh_token_retry_grace_period_seconds >= 0 && var.refresh_token_retry_grace_period_seconds <= 60
    error_message = "refresh_token_retry_grace_period_seconds must be from 0 to 60."
  }
}

variable "authorizer_result_ttl_seconds" {
  description = "How long API Gateway caches a Cognito authorizer result. 0 disables the cache. Amazon Cognito authorizers accept 0 through 3600."
  type        = number
  default     = 0

  validation {
    condition     = var.authorizer_result_ttl_seconds >= 0 && var.authorizer_result_ttl_seconds <= 3600
    error_message = "authorizer_result_ttl_seconds must be from 0 to 3600."
  }
}

variable "stage_rate_limit" {
  description = "Example API Gateway steady-state throttle for the demo stage, in requests per second. This is a configuration value, not the result of a load test, and it must stay within the account quota."
  type        = number
  default     = 100

  validation {
    condition     = var.stage_rate_limit > 0
    error_message = "stage_rate_limit must be greater than 0."
  }
}

variable "stage_burst_limit" {
  description = "Example API Gateway burst throttle for the demo stage. This is a configuration value, not the result of a load test, and it must stay within the account quota."
  type        = number
  default     = 50

  validation {
    condition     = var.stage_burst_limit > 0
    error_message = "stage_burst_limit must be greater than 0."
  }
}

variable "waf_rate_limit" {
  description = "Example AWS WAF rate-based rule limit per source IP for the evaluation window. Amazon Cognito is unrelated; AWS WAF allows 10 through 2000000000. The number shipped here is an example, not a measured threshold. AWS WAF applies limiting near the limit and does not guarantee an exact match."
  type        = number
  default     = 2000

  validation {
    condition     = var.waf_rate_limit >= 10 && var.waf_rate_limit <= 2000000000
    error_message = "waf_rate_limit must be from 10 to 2000000000."
  }
}

variable "waf_rate_evaluation_window_seconds" {
  description = "AWS WAF rate-based evaluation window. Valid values are 60, 120, 300, and 600. 300 is the service default."
  type        = number
  default     = 300

  validation {
    condition     = contains([60, 120, 300, 600], var.waf_rate_evaluation_window_seconds)
    error_message = "waf_rate_evaluation_window_seconds must be 60, 120, 300, or 600."
  }
}

variable "partner_source_cidrs" {
  description = "Optional IPv4 CIDR allow list. When empty, AWS WAF does not filter by source address. Leave it empty when partners do not have stable egress addresses."
  type        = list(string)
  default     = []

  validation {
    condition = alltrue([
      for cidr in var.partner_source_cidrs :
      can(cidrhost(cidr, 0)) && !strcontains(cidr, ":")
    ])
    error_message = "partner_source_cidrs must be IPv4 CIDR blocks."
  }
}

variable "deletion_protection" {
  description = "Cognito user pool deletion protection. INACTIVE lets terraform destroy remove the demo pool. Use ACTIVE for a pool you mean to keep."
  type        = string
  default     = "INACTIVE"

  validation {
    condition     = contains(["ACTIVE", "INACTIVE"], var.deletion_protection)
    error_message = "deletion_protection must be ACTIVE or INACTIVE."
  }
}
