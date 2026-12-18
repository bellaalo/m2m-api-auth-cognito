# Cognito OAuth for third-party APIs

This repository is a **reference demo** for IAM engineers. It deploys a small records API and the Amazon Cognito configuration two kinds of partner applications use to call it:

- A confidential machine client uses the OAuth 2.0 **client credentials** grant and calls `POST /oauth2/token`.
- A public application acting for a signed-in user uses the **authorization code** grant with **PKCE** (`S256`).

The API is an Amazon API Gateway REST API. A Cognito user pool authorizer requires a custom scope on each business method. AWS WAF is associated with the stage. Each partner gets its own app client. Confidential client secrets are stored in AWS Secrets Manager.

Deploy it to learn the wiring and to rehearse partner onboarding. Do a separate design review before you use any of it as a production control. Nothing in this repository is a measured capacity, error rate, or cost figure.

## What the demo deploys

| Partner | Grant | Client secret | Scopes on the app client |
| --- | --- | --- | --- |
| `northwind-sync` | client credentials | yes | `records-api/read`, `records-api/write` |
| `contoso-reader` | client credentials | yes | `records-api/read` |
| `fabrikam-portal` | authorization code + PKCE | no | `openid`, `records-api/read` |

The resource server identifier is `records-api`. Its scopes are `read` and `write`.

| Route | Auth | Scope |
| --- | --- | --- |
| `GET /health` | none | none |
| `GET /records` | Cognito access token | `records-api/read` |
| `POST /records` | Cognito access token | `records-api/write` |

`GET /records` returns an empty list. `POST /records` echoes the JSON object and sets `"stored": false`. The function does not persist data. `GET /health` returns `{"status":"ok"}`. AWS WAF still evaluates `/health`.

## Architecture

```mermaid
flowchart LR
  subgraph partners [Partner applications]
    m2m[Confidential M2M client]
    pkce[Public PKCE client]
  end
  cognito[Cognito user pool]
  secrets[Secrets Manager]
  waf[AWS WAF]
  api[API Gateway REST API]
  lambda[Records Lambda]
  m2m -->|client credentials| cognito
  m2m -->|GetSecretValue| secrets
  pkce -->|authorization code and PKCE| cognito
  m2m --> waf
  pkce --> waf
  waf --> api
  api -->|Cognito authorizer| cognito
  api --> lambda
```

The partner sends one HTTPS request to API Gateway. AWS WAF is evaluated on the stage before the Cognito authorizer. The diagrams below show that order as its own step so the control is visible.

### Client credentials

```mermaid
sequenceDiagram
  autonumber
  participant Partner as Partner service
  participant Cognito as Cognito /oauth2/token
  participant WAF as AWS WAF
  participant APIGW as API Gateway
  participant Lambda as Records Lambda

  Partner->>Cognito: POST grant_type=client_credentials, Basic client_id:client_secret, scope
  Cognito-->>Partner: access_token, expires_in, token_type
  Partner->>WAF: GET /records, Authorization Bearer access_token
  WAF->>APIGW: request allowed
  APIGW->>APIGW: user pool authorizer and records-api/read
  APIGW->>Lambda: proxy event with access-token claims
  Lambda-->>Partner: 200 and an empty records list
```

A successful client credentials response contains an access token. It does not contain an ID token or a refresh token. In a machine access token, `sub` and `client_id` are the same value, and that value is the app client ID. It is not a user identifier. The token's `scope` claim lists the custom scopes that were granted.

### Authorization code and PKCE

```mermaid
sequenceDiagram
  autonumber
  participant User
  participant App as Partner app
  participant Cognito as Cognito managed login
  participant WAF as AWS WAF
  participant APIGW as API Gateway
  participant Lambda as Records Lambda

  App->>App: code_verifier and S256 code_challenge
  App->>User: open /oauth2/authorize
  User->>Cognito: sign in
  Cognito-->>App: redirect with code and state
  App->>Cognito: POST grant_type=authorization_code and code_verifier
  Cognito-->>App: access_token, id_token, refresh_token
  App->>WAF: GET /records with the access token
  WAF->>APIGW: request allowed
  APIGW->>APIGW: user pool authorizer and records-api/read
  APIGW->>Lambda: proxy event
  Lambda-->>App: 200 and an empty records list
```

The sample PKCE client is a public client. It has no client secret. Cognito's authorization server accepts `code_challenge_method=S256` and does not accept `plain`.

## Design decisions

**REST API, regional endpoint.** AWS WAF associates a regional web ACL with an API Gateway REST API stage. This stack uses a regional REST API so the web ACL attaches to the stage directly. The token source is the `Authorization` header. Methods that need an access token set `authorization_scopes`. API Gateway allows the call when any scope listed on the method is present in the token, so each business method lists exactly one scope.

**No `aud` regex on the authorizer.** The optional token-validation expression on a Cognito authorizer checks `aud`. An access token includes `aud` when the client requested resource binding. This demo does not use resource binding, so an `aud` check would reject the access tokens the partners send. Scope checks are how this API chooses the route.

**One user pool, one app client per partner.** Scopes assigned to that client are the privilege boundary. `contoso-reader` can call `GET /records` and receives `403` from the authorizer on `POST /records`. A second client in the same pool can hold a different scope list without a second user pool. The Lambda also requires `token_use` to be `access` and `client_id` to be one of the clients this stack created. The allowlist fails closed when `ALLOWED_CLIENT_IDS` is empty. That check is there so a client created outside this stack is still rejected by the function after the authorizer has accepted a token from this pool.

**Machine clients and user clients are different app clients.** Cognito allows the client credentials grant only on an app client that has a client secret and that does not also allow the authorization-code or implicit grant. The public client allows the authorization-code grant only. Its explicit auth flow list is `ALLOW_USER_SRP_AUTH`, so the client does not enable `ALLOW_REFRESH_TOKEN_AUTH`. Refresh for that client goes to `/oauth2/token` with `grant_type=refresh_token`. With rotation enabled, that grant returns a new refresh token.

**The public client does not receive `aws.cognito.signin.user.admin`.** That scope lets a holder call user-pool APIs as the user. A third-party records app in this demo gets `openid` and `records-api/read`. `openid` is what causes Cognito to issue an ID token. The API call still uses the access token.

**Attribute permissions are narrowed to `preferred_username`.** If you omit read and write attribute lists, `CreateUserPoolClient` grants every user attribute. This module sets both lists to `preferred_username` so the grant is explicit. Machine access tokens still carry custom scopes, not that attribute.

**User directory settings match a demo pool.** Self-service sign-up is off. Account recovery is `admin_only`. The password policy requires 12 characters with upper, lower, numeric, and symbol characters. MFA is off because this pool has no SMS role and no software-token MFA configuration. For a workforce user, federate the user pool to the enterprise identity provider and apply MFA there. This stack does not create that provider.

**Feature plan is Essentials.** Access-token customization with pre token generation `V2_0` or `V3_0` requires Essentials or Plus. The pool uses Essentials so the optional V3 trigger can be attached later. Client credentials requests have a price that is separate from the monthly active user price. See [Amazon Cognito pricing](https://aws.amazon.com/cognito/pricing/). This README does not restate prices.

**Authorizer cache is off.** `authorizer_result_ttl_in_seconds` is `0`, so API Gateway does not reuse an earlier authorizer result. Token revocation is enabled on every app client. Raising the TTL caches decisions for up to the value you set, and the Cognito authorizer accepts 0 through 3600 seconds.

**WAF is in front, with example thresholds.** The web ACL is regional and associated with the stage. AWS documents that WAF rules run before resource policies, IAM, Lambda authorizers, and Cognito authorizers. The ACL allows by default and then adds:

- an optional IPv4 source allow list, omitted when `partner_source_cidrs` is empty
- a rate-based rule, default 2000 requests per source IP per 300 seconds
- `AWSManagedRulesCommonRuleSet`, with `SizeRestrictions_BODY` and `CrossSiteScripting_BODY` set to count
- `AWSManagedRulesKnownBadInputsRuleSet`
- `AWSManagedRulesAmazonIpReputationList`

The rate limit is an example configuration. AWS WAF allows a limit from 10 through 2000000000. Valid evaluation windows are 60, 120, 300, and 600 seconds, and 300 is the service default. AWS WAF applies limiting near the configured limit and does not guarantee an exact match. Changing a rate-based rule that is already in use resets its counters. The two counted rules in the common rule group can match a JSON body; sampled requests are enabled so you can see what matched before you change a rule back to block. The source allow list is off by default because partner egress addresses are often dynamic.

The stage throttle is 100 requests per second steady and 50 burst. Those are example stage settings. They have to stay inside the account's API Gateway throttle quota. This README does not copy quota numbers because they vary. See the [API Gateway quotas](https://docs.aws.amazon.com/apigateway/latest/developerguide/limits.html) and [Cognito quotas](https://docs.aws.amazon.com/cognito/latest/developerguide/quotas.html).

Execution logging is off and `data_trace_enabled` is false, so the stage is not configured to write full request and response data to CloudWatch Logs. Turning execution logging on also requires the account-level API Gateway CloudWatch role, which this stack leaves alone because that role is shared by every REST API in the Region.

**Prefix domain.** The token and authorize endpoints live on a Cognito prefix domain: `https://<prefix>.auth.<region>.amazoncognito.com`. Prefix domains are unique per Region, and the prefix cannot contain `aws`, `amazon`, or `cognito`. This stack appends a short random suffix. `GetClientToken` is the domainless alternative for client credentials. The samples use `/oauth2/token`, so the domain is part of the demo. The hostname above is the commercial partition form.

## Token lifetimes

CreateUserPoolClient describes access and ID token validity as a duration of 1 through 86400 seconds, and it uses one hour when you omit the setting. The same API describes refresh-token validity as 0 through 315360000 seconds. Zero is replaced with the 30-day default. The refresh-token guide describes a usable range of 60 minutes through 10 years, with a 30-day default. The AWS provider used here rejects access and ID token lifetimes outside 5 minutes through 24 hours, and refresh token lifetimes outside 60 minutes through 315360000 seconds. This module's variables use whole minutes and days inside those provider bounds: access and ID tokens from 5 to 1440 minutes, refresh tokens from 1 to 3650 days.

| Client | Access token | ID token | Refresh token | Rotation |
| --- | --- | --- | --- | --- |
| Machine partners | 60 minutes | 60 minutes configured, not issued | 30 days configured, not issued | off |
| `fabrikam-portal` | 60 minutes | 60 minutes | 30 days | on, 10 second retry grace |

Sixty minutes is the service default for access and ID tokens. It is the value this demo ships. A shorter machine access token shortens the usefulness of a stolen token and increases how often the partner calls the token endpoint. Those calls are client credentials requests, which Cognito bills apart from monthly active users. This repository does not choose a lifetime from a measurement. Set `access_token_minutes` on a partner when you want a different value inside the range above.

Client credentials has no refresh token. The long-lived credential is the client secret. The partner asks `/oauth2/token` for a new access token when the current one expires.

The user-delegated client uses the 30-day refresh default. Set `refresh_token_days` when a third-party session should end sooner. Rotation is enabled. Cognito returns a new refresh token from `/oauth2/token` when rotation is on, and each new refresh token stays inside the original validity window. Rotation does not extend that window. The retry grace period is 10 seconds. Cognito allows 0 through 60 seconds. `ALLOW_REFRESH_TOKEN_AUTH` is not enabled on this client, because that InitiateAuth flow does not work together with rotation.

If the partner omits `scope` on a client credentials request, Cognito puts every scope allowed on that app client into the access token. The samples always send the scope they need. A request that mixes an allowed scope with a scope the client may not have is rejected. Cognito returns `invalid_grant` when the scope exists and the client may not have it, and `invalid_scope` when the scope does not exist.

## Security notes

- Treat this as a reference demo. Review the user pool, the app clients, the authorizer, and the web ACL against your own threat model before production use.
- Store Terraform state in an encrypted remote backend. `client_secret` is in state for every confidential client, because this stack reads the secret the provider returns and writes it to Secrets Manager.
- Give a partner `secretsmanager:GetSecretValue` on that partner's secret ARN only. The secret policy denies `secretsmanager:*` when `aws:SecureTransport` is false. It does not grant a read.
- Keep the client secret out of shell history, URLs, logs, and source control. The sample client reads `--secret-json` or Secrets Manager and does not print the secret or the access token.
- Send the access token in `Authorization: Bearer`. The records routes require custom scopes, and the Lambda rejects a token whose `token_use` is not `access`.
- Keep client credentials as the only OAuth flow on a machine client. Keep the authorization-code flow, with PKCE, as the flow for a public user-delegated app. Cognito does not issue a client credentials token to a client that also allows an interactive grant.
- Register exact callback and logout URLs for the public client. Cognito requires HTTPS, with an exception for `http://localhost`, `http://127.0.0.1`, and `http://[::1]` for testing. A registered loopback URL accepts any port at runtime. Other hosts require an exact match. Callback URLs cannot include a fragment.
- Do not put a client secret in a browser or mobile app. `fabrikam-portal` is public for that reason.
- The pre token generation sample adds a claim and does not add scopes. Adding a scope in that trigger grants it even when the app client was not allowed to request it.
- The user pool has no MFA and no federated identity provider. Those are demo limits, called out above.
- `/health` is unauthenticated and returns a static object. WAF still applies.
- The sample `POST` does not store the body. Do not send real personal data to it.

## Secret rotation

Confidential partners get an operator-managed secret named `<prefix>/partners/<partner>/cognito-app-client`. `SecretString` uses the field names from Cognito's managed-secret JSON, plus the fields the sample client needs:

```json
{
  "userPoolId": "us-east-1_example",
  "userPoolClientId": "exampleclientid",
  "clientSecretValue": "example-client-secret",
  "tokenUrl": "https://example.auth.us-east-1.amazoncognito.com/oauth2/token",
  "authorizeUrl": "https://example.auth.us-east-1.amazoncognito.com/oauth2/authorize",
  "scopes": ["records-api/read"],
  "grantType": "client_credentials",
  "apiBaseUrl": "https://example.execute-api.us-east-1.amazonaws.com/demo"
}
```

The public client has no secret and no Secrets Manager item.

This stack does not turn on Cognito's managed secret. The `aws_cognito_user_pool_client` resource in the pinned AWS provider does not expose `PublishSecretsInAWSSecretsManager`. The operator-managed secret also has no rotation Lambda. A Lambda that called `AddUserPoolClientSecret`, or that flipped the managed-secret flag, would drift from the Terraform resource that still stores the original `client_secret`.

Cognito's own managed secret is the rotation path to use when you outgrow this demo:

1. Create the app client with `GenerateSecret` true and `PublishSecretsInAWSSecretsManager` true, or set the flag later with `UpdateUserPoolClient` on a client that already has a generated secret.
2. The API returns `ClientSecretArn` and does not return the plaintext secret. Read `clientSecretValue` from Secrets Manager. The sample parser accepts that shape.
3. Cognito rotates the secret. The default schedule is every 7 days. The first rotation starts when managed secrets are turned on. There is no customer rotation Lambda and no downtime. An app client holds at most two secret values. The previous value keeps working until the next rotation. On the default schedule, a value you have read stays valid for 7 to 14 days, depending on when you read it.
4. Read the secret when the process starts, and refresh the cache more often than the secret rotates. If Cognito rejects the secret, read it again and retry the token request once. The sample client does that retry when you pass `--secret-json` or `--secret-id`.
5. `AddUserPoolClientSecret` and `DeleteUserPoolClientSecret` fail for a managed client. You cannot supply your own secret value together with `PublishSecretsInAWSSecretsManager` true.
6. Deleting a managed app client deletes the Secrets Manager secret immediately, with no recovery window. The operator-managed secrets in this stack use a 7-day recovery window.
7. Managed client-secret rotation and refresh-token rotation are independent. A confidential client that refreshes a user session still presents its client secret.
8. The default encryption key is the Secrets Manager AWS managed key `aws/secretsmanager`. A customer managed key needs a key policy for `AWSServiceRoleForAmazonCognitoIdp` and for the application role that calls `GetSecretValue`. Cognito's app-client documentation includes the policy statements. Standard Secrets Manager charges apply. See [AWS Secrets Manager pricing](https://aws.amazon.com/secrets-manager/pricing/).

To rotate a partner while staying on this Terraform stack, add a new partner key with the same scopes, apply, move the partner to the new secret, then remove the old key and apply again. Deleting the app client stops new tokens for that client ID. Update the partner before you destroy the old client.

## Pre token generation V3

Machine access-token customization uses pre token generation event version `V3_0`. Cognito sends that event for client credentials and for `GetClientToken` only when the trigger version is `V3_0`. `V2_0` customizes access tokens for user authentication and does not run for client credentials. `V1_0`, `V2_0`, and `V3_0` require Essentials or Plus. The March 2025 launch announcement excluded the AWS GovCloud (US) Regions. Check the current Region list in the [pre token generation documentation](https://docs.aws.amazon.com/cognito/latest/developerguide/user-pool-lambda-pre-token-generation.html) before you depend on `V3_0`.

`enable_pre_token_generation` defaults to false. Set it to true and apply when you want the sample function attached. The function runs only for `TokenGeneration_ClientCredentials`. It sets `partner_client_id` from `callerContext.clientId` under `response.claimsAndScopeOverrideDetails.accessTokenGeneration.claimsToAddOrOverride`. It removes `scopesToAdd` and `scopesToSuppress` if they are present. User-authentication triggers are returned unchanged.

M2M invocations of a version-three trigger are priced separately from monthly active users. The pricing page is linked above. This repository does not restate that price.

## Partner onboarding

1. Add one entry to `partners` in `infra/terraform.tfvars`. Use a new key. Machine partners set `grant_type` to `client_credentials` and list only the scopes they need (`read`, `write`, or both). Leave `callback_urls` empty. User-delegated partners set `grant_type` to `authorization_code`, list scopes, and set the real callback and logout URLs.
2. Choose token lifetimes inside the ranges in the token section. The defaults are the service defaults described there.
3. From `infra/`, run `terraform plan` and `terraform apply`.
4. Read `partner_client_ids`, `partner_scopes`, `token_endpoint`, and `api_base_url`. For a confidential partner, also read `partner_secret_arns`. Terraform does not print the secret.
5. For a confidential partner, grant their runtime role `secretsmanager:GetSecretValue` on that ARN. Give them the secret ARN, the token URL, and the scope string. They should read the secret at runtime. The sample command is below.
6. For the public partner, give them the client ID, the authorize URL, the token URL, the redirect URI, and the scope string `openid records-api/read`. There is no secret to deliver.
7. Confirm the app client with `aws cognito-idp describe-user-pool-client`. Check `AllowedOAuthFlows`, `AllowedOAuthScopes`, and `ExplicitAuthFlows`. A machine client should allow `client_credentials` only.
8. Ask the partner to call `GET /records` with a token whose scope is `records-api/read`, and, when they have it, `POST /records` with `records-api/write`.

### Call the API as a machine partner

```bash
python3 scripts/partner_m2m_client.py get-records --secret-json ./northwind.json
```

`--secret-id` reads the same JSON from Secrets Manager when boto3 is installed (`pip install -e ".[aws]"`). Flags and the environment variables `PARTNER_TOKEN_URL`, `PARTNER_CLIENT_ID`, `PARTNER_CLIENT_SECRET`, `PARTNER_SCOPE`, and `PARTNER_API_BASE_URL` override the file. `create-record` sends a JSON object:

```bash
python3 scripts/partner_m2m_client.py create-record \
  --secret-json ./northwind.json \
  --body '{"name":"demo"}'
```

The client uses `client_secret_basic`: the token request body contains `grant_type`, `client_id`, and `scope`, and the secret is only in the `Authorization` header.

### Call the API as the public partner

Create a local user first. The pool does not allow self-service sign-up, and this command suppresses the invitation message so you do not need an email identity:

```bash
aws cognito-idp admin-create-user \
  --user-pool-id "$(terraform -chdir=infra output -raw user_pool_id)" \
  --username demo-user \
  --message-action SUPPRESS

aws cognito-idp admin-set-user-password \
  --user-pool-id "$(terraform -chdir=infra output -raw user_pool_id)" \
  --username demo-user \
  --password 'replace-with-a-password-meeting-the-pool-policy' \
  --permanent
```

The password has to meet the pool policy: 12 characters, with upper, lower, numeric, and symbol characters.

```bash
python3 scripts/partner_pkce_client.py \
  --authorize-url "$(terraform -chdir=infra output -raw authorize_endpoint)" \
  --token-url "$(terraform -chdir=infra output -raw token_endpoint)" \
  --client-id "$(terraform -chdir=infra output -json partner_client_ids | python3 -c 'import json,sys; print(json.load(sys.stdin)["fabrikam-portal"])')" \
  --redirect-uri http://localhost:8080/callback \
  --scope "openid records-api/read" \
  --api-base-url "$(terraform -chdir=infra output -raw api_base_url)"
```

Open the URL the script prints, sign in as `demo-user`, and paste the full redirect URL. The script checks `state`, sends `code_verifier` to `/oauth2/token`, and calls `GET /records` with the access token. A library function, `partner_client.pkce.refresh_tokens`, refreshes at the same token endpoint. The CLI does not accept a refresh token as an argument, so the token does not land in the process list.

## Partner offboarding

1. Remove the partner's key from `partners`.
2. `terraform apply`. That deletes the app client. For a confidential partner it also schedules the operator-managed secret for deletion after the 7-day recovery window, and it removes the client ID from the Lambda allowlist.
3. Confirm `describe-user-pool-client` returns not found, and confirm the partner's secret ARN is no longer in `partner_secret_arns`.
4. Tell the partner to stop using the client ID. Tokens already issued remain bearer credentials until they expire. After this apply, the Lambda rejects a `client_id` that is no longer in `ALLOWED_CLIENT_IDS`. The authorizer still accepts a valid access token from this user pool until that token expires, and the function is what rejects the removed client.
5. If you had moved that client to a Cognito-managed secret, deleting the app client deletes the Secrets Manager secret immediately and the secret cannot be recovered. That is a different recovery behavior from the 7-day window on the secrets this stack creates.
6. No WAF change is required for an offboarding unless you had put that partner's addresses in `partner_source_cidrs`.

## Deploy

Terraform 1.6 or newer and AWS credentials are required. The continuous integration workflow runs `terraform validate`. It does not run `terraform apply`.

```bash
cd infra
terraform init
terraform plan
terraform apply
```

The root module has no remote backend block. Configure an encrypted backend before you apply anywhere but a sandbox. `examples/partners.tfvars.example` shows the input shape. Copy the values you want into `infra/terraform.tfvars`.

Outputs you will use: `user_pool_id`, `token_endpoint`, `authorize_endpoint`, `api_base_url`, `records_url`, `health_url`, `partner_client_ids`, `partner_scopes`, `partner_secret_arns`.

Destroy the demo with `terraform destroy` while `deletion_protection` is `INACTIVE`. Set it to `ACTIVE` on a pool you intend to keep, and turn it back to `INACTIVE` before destroy.

## Tests

```bash
python3 -m pip install -e ".[dev]"
python3 -m pytest
```

The tests cover the Lambda allowlist and scope checks, the V3 trigger's refusal to add scopes, the RFC 7636 appendix B `S256` vector, the client credentials request shape, one secret reload after `invalid_client`, and the presence of the Terraform resources this README describes. They do not call AWS.

GitHub Actions runs pytest, `terraform fmt -check`, and `terraform validate` on Ubuntu with Python 3.12 and Terraform 1.17.3.

## Further reading

- [OAuth 2.0 grants](https://docs.aws.amazon.com/cognito/latest/developerguide/federation-endpoints-oauth-grants.html)
- [The token endpoint](https://docs.aws.amazon.com/cognito/latest/developerguide/token-endpoint.html)
- [Scopes, M2M, and resource servers](https://docs.aws.amazon.com/cognito/latest/developerguide/cognito-user-pools-define-resource-servers.html)
- [App client settings](https://docs.aws.amazon.com/cognito/latest/developerguide/user-pool-settings-client-apps.html), including managed Secrets Manager secrets
- [CreateUserPoolClient](https://docs.aws.amazon.com/cognito-user-identity-pools/latest/APIReference/API_CreateUserPoolClient.html)
- [PKCE in authorization code grants](https://docs.aws.amazon.com/cognito/latest/developerguide/using-pkce-in-authorization-code.html)
- [Access tokens, including the machine-to-machine payload](https://docs.aws.amazon.com/cognito/latest/developerguide/amazon-cognito-user-pools-using-the-access-token.html)
- [Refresh tokens](https://docs.aws.amazon.com/cognito/latest/developerguide/amazon-cognito-user-pools-using-the-refresh-token.html)
- [User pool domains](https://docs.aws.amazon.com/cognito/latest/developerguide/cognito-user-pools-assign-domain.html)
- [Pre token generation Lambda trigger](https://docs.aws.amazon.com/cognito/latest/developerguide/user-pool-lambda-pre-token-generation.html)
- [Cognito user pools as an API Gateway authorizer](https://docs.aws.amazon.com/apigateway/latest/developerguide/apigateway-integrate-with-cognito.html)
- [Configure the authorizer and authorization scopes](https://docs.aws.amazon.com/apigateway/latest/developerguide/apigateway-enable-cognito-user-pool.html)
- [AWS WAF on API Gateway REST APIs](https://docs.aws.amazon.com/apigateway/latest/developerguide/apigateway-control-access-aws-waf.html)
- [AWS WAF rate-based rule settings](https://docs.aws.amazon.com/waf/latest/developerguide/waf-rule-statement-type-rate-based-high-level-settings.html)
- [IETF RFC 6749](https://www.rfc-editor.org/rfc/rfc6749) and [IETF RFC 7636](https://www.rfc-editor.org/rfc/rfc7636)

License: [MIT](LICENSE).
