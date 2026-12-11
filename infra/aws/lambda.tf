locals {
  function_name = "lecturebox-pdf-processor"
}

# ---------------------------------------------------------------------------
# Callback key shared with Google Secret Manager. Terraform creates the secret
# only; the value is added by hand (aws secretsmanager put-secret-value).
# ---------------------------------------------------------------------------
resource "aws_secretsmanager_secret" "callback_key" {
  name                    = "lecturebox/callback-key"
  description             = "HMAC key for POST /internal/processed on Cloud Run"
  recovery_window_in_days = 0
}

# ---------------------------------------------------------------------------
# Lambda: S3 ObjectCreated on uploads/*.pdf -> page count, preview -> signed callback
# ---------------------------------------------------------------------------
data "archive_file" "pdf_processor" {
  type        = "zip"
  source_dir  = "${path.module}/${var.lambda_package_dir}"
  output_path = "${path.module}/${var.lambda_package_dir}.zip"
}

resource "aws_cloudwatch_log_group" "pdf_processor" {
  name              = "/aws/lambda/${local.function_name}"
  retention_in_days = 7
}

resource "aws_iam_role" "pdf_processor" {
  name        = "lecturebox-pdf-processor"
  description = "Execution role of the PDF processor Lambda"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

# Least privilege: read uploads/, write processed/ (never uploads/, so it cannot trigger itself),
# read one secret, write its own log group.
resource "aws_iam_role_policy" "pdf_processor" {
  name = "lecturebox-pdf-processor"
  role = aws_iam_role.pdf_processor.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "ReadUploads"
        Effect   = "Allow"
        Action   = "s3:GetObject"
        Resource = "${aws_s3_bucket.uploads.arn}/uploads/*"
      },
      {
        Sid      = "WriteResults"
        Effect   = "Allow"
        Action   = "s3:PutObject"
        Resource = "${aws_s3_bucket.uploads.arn}/processed/*"
      },
      {
        Sid      = "ReadCallbackKey"
        Effect   = "Allow"
        Action   = "secretsmanager:GetSecretValue"
        Resource = aws_secretsmanager_secret.callback_key.arn
      },
      {
        Sid      = "Logs"
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${aws_cloudwatch_log_group.pdf_processor.arn}:*"
      },
    ]
  })
}

resource "aws_lambda_function" "pdf_processor" {
  function_name    = local.function_name
  description      = "Reads page count and preview of uploaded PDFs and reports them to the API"
  role             = aws_iam_role.pdf_processor.arn
  runtime          = "python3.12"
  architectures    = ["arm64"]
  handler          = "handler.handler"
  filename         = data.archive_file.pdf_processor.output_path
  source_code_hash = data.archive_file.pdf_processor.output_base64sha256
  memory_size      = 512
  timeout          = 60

  environment {
    variables = {
      API_URL            = var.api_url
      CALLBACK_SECRET_ID = aws_secretsmanager_secret.callback_key.name
    }
  }

  depends_on = [aws_cloudwatch_log_group.pdf_processor, aws_iam_role_policy.pdf_processor]
}

resource "aws_lambda_permission" "s3" {
  statement_id   = "AllowUploadsBucket"
  action         = "lambda:InvokeFunction"
  function_name  = aws_lambda_function.pdf_processor.function_name
  principal      = "s3.amazonaws.com"
  source_arn     = aws_s3_bucket.uploads.arn
  source_account = local.account_id
}

resource "aws_s3_bucket_notification" "uploads" {
  bucket = aws_s3_bucket.uploads.id

  lambda_function {
    lambda_function_arn = aws_lambda_function.pdf_processor.arn
    events              = ["s3:ObjectCreated:*"]
    filter_prefix       = "uploads/"
    filter_suffix       = ".pdf"
  }

  depends_on = [aws_lambda_permission.s3]
}
