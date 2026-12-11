# Term Project: LectureBox (bireysel, multi-cloud)

Özkan Damdelen'in (20220808057) bireysel projesi. Türkçe, kısa ve net cevap ver; her adımdan önce ne yaptığını bir cümleyle söyle. Repodaki kod, yorumlar, README ve commit mesajları İngilizce.

Teslim: **13 Aralık 2026, 23:59** (Teams). Uygulama küçük kalsın; not bulut mimarisinden geliyor.

## Kesin kurallar

1. Hiçbir secret repoya girmez (geçmiş dahil). Her commit'ten önce `git diff --staged` kontrol et. CI'da gitleaks çalışır.
2. `terraform destroy`, bulutta kaynak silme ve `git push --force` için önce onay al.
3. Bulut girişlerini (`gcloud auth login`, `gcloud auth application-default login`, `az login --tenant <tenant> --allow-no-subscriptions`, `aws login`) kullanıcı yapar.
4. Commit mesajlarına ve PR açıklamalarına Claude'a dair hiçbir satır ekleme.
5. Ücret çıkaracak kaynak yok: NAT gateway, VM, Kubernetes, sürekli açık DB, Cloud Run min instances > 0.
6. **Kod sahipliği:** `../cloudproje` eski ekip reposu. Oradan sadece Özkan'ın yazdığı parçalar (backend, GCP/Entra Terraform, `checks.yml`, `gcp.yml`) alınabilir. Frontend, Lambda, AWS Terraform ve `aws.yml` İkbal'in işidir; onlara bakma, kopyalama, burada sıfırdan yazılır.

## Mimari

| Bileşen | Bulut | Servis |
|---|---|---|
| Web arayüzü | AWS | S3 (private) + CloudFront (OAC), Vite + React + MSAL + GA4 |
| Backend API | GCP | Cloud Run `lecturebox-api` (min 0), FastAPI |
| Veritabanı | GCP | Firestore `(default)`, `notes` koleksiyonu |
| Object storage | AWS | Private S3 uploads bucket (`uploads/`, `processed/`) |
| Event fonksiyonu | AWS | Lambda, S3 `ObjectCreated` tetiklemesi |
| Secrets | GCP + AWS | Secret Manager `lecturebox-callback-key` + Secrets Manager `lecturebox/callback-key` |
| Kimlik | Microsoft | Entra app `LectureBox`, backend JWT doğrular |
| Analitik | Google | GA4, custom event `upload_note` |
| IaC / CI | | Terraform (remote state GCS + S3), GitHub Actions + OIDC |

Bulutlar arası: GCP → AWS keyless (Google ID token → `AssumeRoleWithWebIdentity` → `lecturebox-gcp-uploader`); AWS → GCP HMAC imzalı `POST /internal/processed`.

## İsimler

| Şey | Değer |
|---|---|
| GCP proje | `lecturebox-339712` (us-central1) |
| GitHub repo | `Ozkan177/lecturebox` |
| Entra tenant | `8373201c-b53f-4f69-9404-48f5cc68945b` |
| AWS hesap / bölge | `906860090817` / `eu-north-1` (CI rolü `lecturebox-github-ci`, state `lecturebox-tfstate-906860090817`) |
| Entra client ID | `8e1afce1-477c-4d30-b40b-c8fd0da4838d` (scope `api://8e1afce1-477c-4d30-b40b-c8fd0da4838d/access_as_user`) |
| Cloud Run URL | `https://lecturebox-api-3x3iuffulq-uc.a.run.app` |
| Cloud Run SA unique ID | `116813882991281375326` (`lecturebox-api@lecturebox-339712.iam.gserviceaccount.com`) |
| GCP WIF provider | `projects/543606911765/locations/global/workloadIdentityPools/github/providers/github` |
| CloudFront | `https://d2wujhuadylfw4.cloudfront.net` (distribution `E2PGU0QN9Z943D`) |
| Firebase Hosting (yedek kopya) | `https://lecturebox-339712.web.app` |
| GA4 measurement ID | `G-NTXNJ6ZD90` |

API sözleşmesi ve callback formatı eski projeyle aynı (`backend/app/main.py`, `backend/app/callback.py`).
