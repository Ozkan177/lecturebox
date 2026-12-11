# Architecture

![LectureBox architecture](architecture.png)

The PNG is rendered from the Mermaid source below.

```mermaid
flowchart LR
    user["Student browser<br/>React SPA + MSAL + gtag"]

    subgraph MS["Microsoft Entra ID"]
        entra["App registration LectureBox<br/>scope access_as_user"]
    end

    subgraph AWS["AWS (eu-north-1)"]
        cf["CloudFront<br/>(OAC)"]
        web[("S3 web bucket<br/>private")]
        up[("S3 uploads bucket<br/>uploads/ + processed/")]
        lambda["Lambda lecturebox-pdf-processor<br/>Python 3.12"]
        asm["Secrets Manager<br/>lecturebox/callback-key"]
        role["IAM role<br/>lecturebox-gcp-uploader"]
    end

    subgraph GCP["Google Cloud (us-central1)"]
        run["Cloud Run lecturebox-api<br/>FastAPI, min 0 instances"]
        fs[("Firestore<br/>notes")]
        gsm["Secret Manager<br/>lecturebox-callback-key"]
        ar["Artifact Registry"]
    end

    ga["Google Analytics 4"]
    gh["GitHub Actions"]

    user -- "1 sign in" --> entra
    user -- "2 load app" --> cf --> web
    user -- "3 REST + Bearer token" --> run
    run -. "verify JWT (JWKS)" .-> entra
    run <--> fs
    run -- "4 Google ID token -> AssumeRoleWithWebIdentity" --> role
    user -- "5 PDF via presigned POST" --> up
    up -- "6 ObjectCreated" --> lambda
    lambda --> asm
    lambda -- "7 HMAC-signed callback" --> run
    gsm --> run
    user -. "upload_note event" .-> ga
    gh -- "OIDC -> Workload Identity Federation" --> ar
    gh -- "OIDC -> IAM role" --> cf
```

## Request flow

1. The student signs in with a Microsoft account. MSAL gets an Entra v2 access token for `api://<client-id>/access_as_user`.
2. The single-page app is served by CloudFront from a private S3 bucket (Origin Access Control).
3. The app calls the API on Cloud Run with `Authorization: Bearer <token>`. The API checks signature (JWKS), issuer, audience, expiry and scope, then reads and writes notes in Firestore.
4. For an upload, Cloud Run gets a Google ID token for its service account (audience `lecturebox-aws`) from the metadata server and exchanges it with `sts:AssumeRoleWithWebIdentity` for short-lived credentials of `lecturebox-gcp-uploader`. With those it signs a presigned S3 POST (PDF only, max 10 MB, 5 minutes). No AWS key is stored anywhere on Google Cloud.
5. The browser uploads the PDF straight to S3 as `uploads/{noteId}.pdf`.
6. The S3 `ObjectCreated` event starts the Lambda. It reads the page count, size and a text preview, and writes `processed/{noteId}.json`.
7. The Lambda calls `POST /internal/processed` on Cloud Run, signed with HMAC-SHA256 over `"<timestamp>.<body>"`. The shared key is stored in both clouds' secret managers. The API rejects bad signatures and timestamps more than 300 s off, then marks the note `ready` (or `failed`).

Downloads use a presigned GET (5 minutes), produced the same way as in step 4. The front end sends the GA4 custom events `upload_note` and `download_note`.
