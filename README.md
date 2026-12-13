# LectureBox

A small multi-cloud web app for sharing lecture notes (cloud computing term project, individual).

| | |
|---|---|
| Web app | https://d2wujhuadylfw4.cloudfront.net (CloudFront); the same build also runs on https://lecturebox-339712.web.app (Firebase Hosting, see [Status](#status)) |
| API | https://lecturebox-api-3x3iuffulq-uc.a.run.app/health |
| Demo video | https://youtu.be/vDITU1kz9ko (details in [section 9](#9-demo-video)) |

## 1. Idea

Students sign in with their Microsoft account, upload lecture notes as PDF files and download notes from classmates.
When a PDF is uploaded, an AWS Lambda function reads its page count, size and a short text preview of the first page
and reports the result to the API on Google Cloud. The note card then changes from *processing* to *ready*.

The features are kept small on purpose. The project is about the cloud architecture: two providers that each host
real components and talk to each other in both directions, Microsoft Entra ID for sign-in, everything in Terraform
with remote state, and deployments through GitHub Actions without long-lived credentials.

## 2. Architecture

![LectureBox architecture](docs/architecture.png)

Mermaid source and the numbered request flow: [docs/architecture.md](docs/architecture.md).

## 3. Which component runs where, and why

| Requirement | Cloud | Service | Why this choice |
|---|---|---|---|
| Web interface | AWS | S3 (private) + CloudFront with Origin Access Control; Vite + React + `@azure/msal-browser` | Static files only, so no server is needed; HTTPS on the default CloudFront domain; the bucket is never public. A copy is also deployed to Firebase Hosting (see [Status](#status)) |
| Backend API | Google Cloud | Cloud Run `lecturebox-api`, Python 3.12, FastAPI | Container that scales to zero (min 0 instances), so it costs nothing while idle; free tier |
| Database | Google Cloud | Firestore Native, `(default)` database, `notes` collection | Serverless document store with a free tier, fits small note objects, same project as the API |
| Serverless function | AWS | Lambda `lecturebox-pdf-processor` (Python 3.12, arm64), triggered by S3 `ObjectCreated` on `uploads/*.pdf` | Runs on an event, not on an HTTP call; always-free monthly allowance |
| Object storage | AWS | Private S3 bucket `lecturebox-uploads-<account>` with `uploads/` and `processed/` | The browser uploads and downloads directly with presigned URLs, so files never pass through the API; the Lambda trigger lives next to the data |
| Secrets | both | Google Secret Manager `lecturebox-callback-key`, AWS Secrets Manager `lecturebox/callback-key` | Each side reads the shared HMAC key from its own vault with its own identity |
| Authentication | Microsoft | Entra ID app registration `LectureBox` (single tenant, scope `access_as_user`) | Required by the brief; the API validates the access token itself |
| Analytics | Google | GA4 with the custom events `upload_note` and `download_note` | Required by the brief; sent from the front end with `gtag.js` |
| Container images | Google Cloud | Artifact Registry `lecturebox` | Same region as Cloud Run; a cleanup policy keeps only the latest 3 images (0.5 GB free tier) |
| Infrastructure as code | both | Terraform, state in GCS and S3 | One stack per cloud plus a bootstrap stack per cloud |
| CI/CD | GitHub | GitHub Actions with OIDC to both clouds | No cloud keys stored in GitHub |

**Why AWS + Google Cloud and not Azure.** I could not get an Azure for Students subscription, and the normal Azure free
trial had already been used. AWS and Google Cloud both offer free tiers that cover this app. Entra ID does not need an
Azure subscription: the directory that came with my old Azure account still exists and app registrations are free.
Entra is used only as the identity provider; the two hosting clouds are AWS and Google Cloud.

**Why the split.** Files and the event-driven processing are on AWS (S3 events trigger Lambda natively); the API and
its database are on Google Cloud (Cloud Run + Firestore scale to zero). Every user action therefore crosses both
clouds, which shows the two communication paths below.

## 4. Cross-cloud communication

### 4.1 Google Cloud → AWS: Cloud Run signs S3 URLs without an AWS key

1. Cloud Run asks the metadata server for a Google-signed ID token of its service account
   `lecturebox-api@lecturebox-339712.iam.gserviceaccount.com`, with audience `lecturebox-aws`.
2. It calls `sts:AssumeRoleWithWebIdentity` (an unsigned call, no AWS credentials needed) for the role
   `lecturebox-gcp-uploader`.
3. The role trusts the built-in `accounts.google.com` identity provider only if `accounts.google.com:sub` and
   `accounts.google.com:aud` equal the service account's unique ID and `accounts.google.com:oaud` equals `lecturebox-aws`.
4. STS returns credentials valid for one hour; the API caches them until five minutes before expiry. With them it
   creates a presigned POST (`uploads/{noteId}.pdf`, `application/pdf`, 1 B to 10 MB, 5 minutes) or a presigned GET
   (5 minutes). The role may only `PutObject`/`GetObject` under `uploads/`.

Code: [backend/app/storage.py](backend/app/storage.py), trust policy: [infra/aws/uploads.tf](infra/aws/uploads.tf).

### 4.2 AWS → Google Cloud: the Lambda reports results with a signed request

1. The S3 notification (prefix `uploads/`, suffix `.pdf`) invokes the Lambda asynchronously.
2. The Lambda reads the PDF with `pypdf` (page count, size, first 300 characters of page 1). A file that cannot be read
   is reported as `failed` with an error message.
3. It serialises the result once as compact JSON, stores these bytes as `processed/{noteId}.json` and posts the same
   bytes to `POST /internal/processed` with `X-Timestamp` and
   `X-Signature = hex(HMAC_SHA256(key, "<timestamp>.<body>"))`.
4. The key comes from AWS Secrets Manager and is cached for five minutes, so a rotation needs no redeploy.
5. The API recomputes the signature with the key from Google Secret Manager, compares it in constant time and rejects
   bad signatures or timestamps more than 300 s off with `401`. A non-2xx answer makes the Lambda fail, so S3 retries
   the invocation.

The Lambda role can read `uploads/*`, write `processed/*` (never `uploads/`, so it cannot trigger itself), read one
secret and write its own log group. Both test suites use the same test vector, so both sides sign the same bytes.
Code: [functions/pdf_processor/handler.py](functions/pdf_processor/handler.py), [backend/app/callback.py](backend/app/callback.py).

## 5. How to deploy

### 5.1 Prerequisites

- Terraform >= 1.10, Google Cloud SDK, Azure CLI, AWS CLI v2, Python 3.12, Node 22
- A Google Cloud project with billing, an AWS account, an Entra tenant, a GitHub repository
- Logins are done by a person, never by CI:
  `gcloud auth login`, `gcloud auth application-default login`, `az login --tenant <tenant-id> --allow-no-subscriptions`, `aws login`

### 5.2 Bootstrap (once per cloud, from a laptop)

The bootstrap stacks create the Terraform state bucket and the GitHub OIDC trust. They were **applied once from a
laptop because CI cannot authenticate before the OIDC trust exists**. Afterwards the local state was moved into the
bucket the stack had just created.

```sh
# Google Cloud: APIs, state bucket, Workload Identity pool/provider, CI service account
cd infra/bootstrap/gcp
terraform init && terraform apply
cp backend.tf.example backend.tf && terraform init -migrate-state

# AWS: state bucket (S3 native locking, no DynamoDB), GitHub OIDC provider, CI role
cd infra/bootstrap/aws
terraform init && terraform apply
cp backend.tf.example backend.tf   # fill in the account ID
terraform init -migrate-state
```

The GCP provider only accepts tokens with `assertion.repository == 'Ozkan177/lecturebox'`. The AWS role only accepts
`aud = sts.amazonaws.com` and a `sub` for this repository's pull requests or `main`, in both the classic and GitHub's
newer immutable format (`repo:Ozkan177@<owner-id>/lecturebox@<repo-id>:...`).

### 5.3 Stacks and order: gcp → aws → entra

| Stack | State | Creates | Needs from other stacks |
|---|---|---|---|
| [infra/gcp](infra/gcp) | `gs://lecturebox-tfstate-lecturebox-339712/gcp` | Firestore, Artifact Registry, API service account, Cloud Run (placeholder image), Secret Manager secret (no value), IAM | AWS account ID, Entra client ID, CloudFront domain |
| [infra/aws](infra/aws) | `s3://lecturebox-tfstate-906860090817/aws/terraform.tfstate` | Web bucket + CloudFront, uploads bucket + CORS, `lecturebox-gcp-uploader` role, Lambda + S3 trigger, Secrets Manager secret (no value), log group | Cloud Run URL, service account unique ID |
| [infra/entra](infra/entra) | `gs://lecturebox-tfstate-lecturebox-339712/entra` | App registration, `access_as_user` scope, SPA redirect URIs, admin consent | CloudFront domain |

Values passed between stacks are plain variable defaults (IDs and URLs, not secrets), so there is no dependency cycle.
For a fresh setup, run from the repository root:

```sh
terraform -chdir=infra/gcp init && terraform -chdir=infra/gcp apply        # api_url, api_service_account_unique_id
python functions/pdf_processor/package.py                                   # Lambda package in build/
terraform -chdir=infra/aws init && terraform -chdir=infra/aws apply        # cloudfront_domain, web_bucket, ...
terraform -chdir=infra/entra init && terraform -chdir=infra/entra apply    # client_id
# write client_id, the AWS account ID and cloudfront_domain into infra/gcp/variables.tf and
# cloudfront_domain into infra/entra/variables.tf, then apply both again (CORS, JWT audience, redirect URI)
```

Then add the callback key to both vaults (see section 6). Cloud Run is created with Google's placeholder image and
`ignore_changes` on the image; the real image is deployed by CI. After the first apply, every change to `infra/gcp`
and `infra/aws` goes through a pull request.

`infra/entra` is always applied from a laptop with `az login`. Letting CI change app registrations would require a
directory role (Application Administrator) for a CI identity in the tenant. That is a larger risk than the benefit
for a stack that changes once or twice.

### 5.4 GitHub repository variables

All are **variables**, not secrets. The repository has no GitHub secrets.

| Variable | Value |
|---|---|
| `GCP_PROJECT_ID` | `lecturebox-339712` |
| `GCP_REGION` | `us-central1` |
| `GCP_WIF_PROVIDER` | `projects/543606911765/locations/global/workloadIdentityPools/github/providers/github` |
| `GCP_CI_SERVICE_ACCOUNT` | `lecturebox-github-ci@lecturebox-339712.iam.gserviceaccount.com` |
| `AWS_ACCOUNT_ID` | `906860090817` |
| `AWS_REGION` | `eu-north-1` |
| `AWS_CI_ROLE_ARN` | `arn:aws:iam::906860090817:role/lecturebox-github-ci` |
| `ENTRA_TENANT_ID` | `8373201c-b53f-4f69-9404-48f5cc68945b` |
| `ENTRA_CLIENT_ID` | `8e1afce1-477c-4d30-b40b-c8fd0da4838d` |
| `API_URL` | `https://lecturebox-api-3x3iuffulq-uc.a.run.app` |
| `GA_MEASUREMENT_ID` | `G-NTXNJ6ZD90` |
| `WEB_BUCKET` | `lecturebox-web-906860090817` |
| `CLOUDFRONT_DISTRIBUTION_ID` | output `cloudfront_distribution_id` of `infra/aws` |

### 5.5 CI/CD

| Workflow | Runs on | What it does |
|---|---|---|
| [checks.yml](.github/workflows/checks.yml) | every pull request | gitleaks over the full history, backend `pytest`, Lambda `pytest`, front-end `npm ci && npm run build`, `terraform fmt -check` on all stacks |
| [gcp.yml](.github/workflows/gcp.yml) | PRs and `main` touching `infra/gcp/**` or `backend/**` | PR: OIDC → Workload Identity Federation, `terraform plan`, plan posted as a PR comment. `main`: `terraform apply`, Docker build, push to Artifact Registry, `gcloud run deploy`, `/health` smoke test |
| [firebase.yml](.github/workflows/firebase.yml) | `main` touching `frontend/**` or `firebase.json` | Build the front end with the repository variables, OIDC → Workload Identity Federation, `firebase deploy --only hosting`, smoke test |
| [aws.yml](.github/workflows/aws.yml) | PRs and `main` touching `infra/aws/**`, `functions/**`, `frontend/**`; also after `gcp` succeeds on `main` | PR: package the Lambda, OIDC → IAM role, `terraform plan`, plan posted as a PR comment. `main`: `terraform apply`, front-end build with the repository variables, S3 upload (hashed assets cached for a year, `index.html` with `no-cache`), CloudFront invalidation, smoke test |

`main` is protected by a ruleset: changes only through pull requests, the five checks must pass, no force pushes, no
deletion, no bypass.

## 6. Created by hand, and why

| What | How | Why it is not in Terraform |
|---|---|---|
| Google Cloud project `lecturebox-339712` and its billing link | `gcloud projects create`, `gcloud billing projects link` | Terraform needs an existing project to store its state in |
| GCP budget alert `lecturebox-budget` (200 TRY ≈ 5 USD; 50/90/100 %) | `gcloud billing budgets create` | Required before building anything; the billing account is in TRY |
| AWS budget alert `lecturebox-monthly` (USD 5; 50 % and 100 % actual, 100 % forecast) | `aws budgets create-budget` | Required before building anything |
| First apply of both bootstrap stacks and the state migration | `terraform apply` from a laptop | CI cannot authenticate before the OIDC trust exists |
| First apply of `infra/gcp` and `infra/aws` | `terraform apply` from a laptop | The stacks depend on each other's IDs, and the GitHub variables are only known afterwards; since then CI applies them |
| `infra/entra` applies | `terraform apply` from a laptop | See section 5.3 |
| Callback key **value** in both vaults | Generated locally, added with `gcloud secrets versions add --data-file=<file>` and `aws secretsmanager put-secret-value --secret-string file://<file>`; the file was deleted | A value in Terraform would end up in the state file. Version 1 in Google Secret Manager was disabled on 11 Dec 2026 because a Windows pipe had added a byte-order mark; version 2 is the clean value |
| Entra test users (`Demo Student` for the demo, `E2E Test` for automated browser tests) | `az ad user create` | A password in Terraform would be stored in the state; the users register MFA themselves (tenant security defaults) |
| GA4 property `LectureBox` and its web stream | Google Analytics web UI | There is no official Terraform provider for GA4 |
| GitHub repository, `main` ruleset, repository variables | `gh` CLI | GitHub itself is not managed by Terraform in this project |
| AWS support case for CloudFront | AWS console | New AWS accounts must be verified before CloudFront can be used (see [Status](#status)) |
| Firebase on the Google Cloud project | `google_firebase_project` in `infra/bootstrap/gcp` (Terraform); the default Hosting site `lecturebox-339712` is created by Firebase itself | Firebase creates the default site when it is added to a project, so Terraform does not manage the site resource; the site's content is deployed by `firebase.yml` |

## 7. Cost

Everything scales to zero or is static, so the idle cost is close to nothing.

**Estimate for the project period (December 2026)**

| Cloud | Item | Expected cost | Why |
|---|---|---|---|
| AWS | CloudFront, Lambda, CloudWatch Logs (7-day retention) | USD 0 | Within the always-free monthly allowances |
| AWS | S3 (web build and test PDFs, a few MB) | < USD 0.01 | Tiny storage and request counts |
| AWS | Secrets Manager, 1 secret | ≈ USD 0.40 per month, prorated | The only item with a fixed price; on the AWS Free plan it is paid from the free credits |
| GCP | Cloud Run, Firestore, Artifact Registry, Secret Manager, state bucket | ≈ USD 0 | Free tiers; Cloud Run has min 0 instances, Artifact Registry keeps 3 images |
| both | Budget alerts | USD 0 | Free |
| | **Total** | **< USD 1** | Well below the USD 30 limit |

**Actual cost** (billing data arrives about a day late):

| AWS (Billing → Cost Explorer, by service) | Google Cloud (Billing → Reports, project `lecturebox-339712`) |
|---|---|
| ![AWS cost](docs/cost-aws.png) | ![GCP cost](docs/cost-gcp.png) |

The environment stays up until grading so the links above keep working. After that all resources are removed with
`terraform destroy` (bootstrap stacks and state buckets stay).

## 8. Contribution

| Member | Student No | Contribution |
|---|---|---|
| Özkan Damdelen | 20220808057 | Everything: architecture, backend API, front end, Lambda, Terraform for Google Cloud, AWS and Entra, GitHub Actions workflows, README and demo video |

The backend and the Google Cloud/Entra Terraform started in an earlier team attempt of the same course project, in
which I wrote these parts. When the project became individual I moved my own parts into this repository and wrote
the front end, the Lambda, the AWS Terraform and the AWS workflow from scratch.

## 9. Demo video

**Link:** https://youtu.be/vDITU1kz9ko (unlisted, 9:32)

| Time | Content |
|---|---|
| 0:00–1:12 | Idea and architecture diagram |
| 1:12–5:00 | Running app: Entra sign-in, API refusing a request without a token, PDF upload that triggers the Lambda, Lambda log in CloudWatch, signed callback in the Cloud Run log, the note in Firestore, the *ready* card, download, `upload_note` in GA4 Realtime |
| 5:00–8:30 | Terraform for both clouds, one pipeline run (plan comment on a pull request, deploy after merge), secrets in Google Secret Manager and AWS Secrets Manager (names only) |
| 8:30–9:32 | Costs and what I would improve |

## 10. Security

**Where the secrets are.** The only application secret is the HMAC callback key. It is stored in Google Secret
Manager (readable only by the `lecturebox-api` service account; injected into Cloud Run as an environment variable from
the secret, not as a plain setting) and in AWS Secrets Manager (readable only by the Lambda role). It is not in the
repository, in Terraform code or state, in GitHub, or in any issue or pull request.

**No long-lived cloud credentials anywhere.**
- GitHub Actions → Google Cloud: GitHub OIDC token → Workload Identity Federation → `lecturebox-github-ci`; no JSON key exists.
- GitHub Actions → AWS: GitHub OIDC token → IAM role `lecturebox-github-ci`; no access key exists.
- Cloud Run → AWS: Google ID token → `AssumeRoleWithWebIdentity` (section 4.1).
- Lambda → Cloud Run: HMAC-signed request with a timestamp (section 4.2); the Lambda has no Google credentials.
- Cloud Run → Firestore and Secret Manager: its own service account.

**API.**
- `GET /notes`, `POST /notes` and downloads need an Entra v2 access token. The API checks:
  - the signature against the tenant's JWKS;
  - `iss`, `aud` (the client ID) and `exp`;
  - the `access_as_user` scope.
- Without a token the API answers `401`.
- `/internal/processed` accepts only HMAC-signed requests with a fresh timestamp.
- Cloud Run allows unauthenticated invocation on purpose, because both checks happen in the application.
- CORS allows only the web origins (Firebase Hosting, CloudFront) and `http://localhost:5173`.
- The Entra app is single-tenant.

**Storage.**
- Both S3 buckets block all public access and enforce bucket-owner object ownership.
- The web bucket is readable only by the CloudFront distribution (OAC with `AWS:SourceArn`).
- Uploads and downloads use presigned URLs that expire after 5 minutes. Uploads are limited to `application/pdf` and 10 MB.
- The state buckets are versioned, encrypted and private. The S3 state bucket denies non-TLS access.

**Repository.**
- `.gitignore` covers `.env*`, `*.tfvars`, state files, `.terraform/` and key files.
- gitleaks scans the whole history on every pull request.
- `main` only changes through pull requests with green checks.

**Known trade-offs.** To keep the project small, the CI identities are broader than strictly necessary:
- `lecturebox-github-ci` on Google Cloud has `projectIamAdmin` and `serviceAccountAdmin` so Terraform can manage IAM.
- The AWS CI role can manage `lecturebox-*` roles, buckets and functions. It is explicitly denied changes to itself,
  to the GitHub OIDC provider and to the state bucket's policy, versioning and lifecycle.

Both identities can only be used from this repository's `main` branch and pull requests.

## Status

The new AWS account could not create CloudFront distributions at first (*"Your account must be verified before you
can add new CloudFront resources"*). While the AWS support case was open, I added Firebase Hosting on the Google Cloud
project as a second home for the same build, so the app was reachable over HTTPS in any case. AWS verified the account
on 11 Dec 2026, and CloudFront now serves the app (`enable_cloudfront = true` in
[infra/aws/variables.tf](infra/aws/variables.tf)). Firebase Hosting stays as a second copy; both origins are allowed in
the API CORS, the uploads bucket CORS and the Entra redirect URIs.

## Repository layout

| Path | Content |
|---|---|
| [backend/](backend) | FastAPI API for Cloud Run, with tests |
| [frontend/](frontend) | Vite + React + MSAL + GA4 |
| [functions/pdf_processor/](functions/pdf_processor) | Lambda, packaging script and tests |
| [infra/bootstrap/gcp](infra/bootstrap/gcp), [infra/bootstrap/aws](infra/bootstrap/aws) | State buckets and GitHub OIDC trust |
| [infra/gcp](infra/gcp), [infra/aws](infra/aws), [infra/entra](infra/entra) | Application stacks |
| [.github/workflows/](.github/workflows) | `checks`, `gcp`, `aws`, `firebase` |
| [docs/](docs) | Architecture diagram and cost screenshots |

## Run locally

```sh
cd frontend
cp .env.example .env.local    # API URL, tenant ID, client ID (not secrets)
npm install && npm run dev    # http://localhost:5173, uses the deployed API
```
