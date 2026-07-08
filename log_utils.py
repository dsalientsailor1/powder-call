
import logging
import os
import sys
def validate_email_env():
    """
    Validates that all required email env vars are set if LOG_EMAIL_ENABLED is true.
    Returns True if valid, False otherwise.
    """
    required = [
        "LOG_EMAIL_ENABLED", "LOG_EMAIL_TO", "LOG_EMAIL_SUBJECT", "SMTP_HOST", "SMTP_PORT", "SMTP_USERNAME", "SMTP_PASSWORD", "SMTP_FROM"
    ]
    missing = [k for k in required if not os.getenv(k)]
    if os.getenv("LOG_EMAIL_ENABLED", "false").lower() == "true" and missing:
        print(f"Missing required email env vars: {', '.join(missing)}")
        return False
    return True

def validate_cloud_env():
    """
    Validates that all required cloud env vars are set for the selected provider.
    Returns True if valid, False otherwise.
    """
    provider = os.getenv("LOG_CLOUD_PROVIDER", "none").lower()
    if provider == "s3":
        required = ["AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_DEFAULT_REGION", "LOG_S3_BUCKET"]
        missing = [k for k in required if not os.getenv(k)]
        if missing:
            print(f"Missing required S3 env vars: {', '.join(missing)}")
            return False
    elif provider == "azure":
        required = ["AZURE_STORAGE_CONNECTION_STRING", "LOG_AZURE_CONTAINER"]
        missing = [k for k in required if not os.getenv(k)]
        if missing:
            print(f"Missing required Azure env vars: {', '.join(missing)}")
            return False
    return True



def get_transcript_logger(log_file="transcript.log"):
    """
    Returns a logger for transcript logging, creating it if needed.
    """
    logger = logging.getLogger("transcript")
    logger.setLevel(logging.INFO)
    if not logger.hasHandlers():
        file_handler = logging.FileHandler(log_file)
        file_handler.setFormatter(logging.Formatter('%(asctime)s %(message)s'))
        logger.addHandler(file_handler)
        # Mirror transcript entries to stdout so they show up in the console too
        stream_handler = logging.StreamHandler(sys.stdout)
        stream_handler.setFormatter(logging.Formatter('%(asctime)s %(message)s'))
        logger.addHandler(stream_handler)
    return logger


def upload_log_to_s3(file_path, bucket_name, object_name=None):
    """
    Uploads a file to an S3 bucket.
    Requires boto3 and AWS credentials configured.
    """
    import boto3
    s3 = boto3.client('s3')
    if object_name is None:
        object_name = os.path.basename(file_path)
    s3.upload_file(file_path, bucket_name, object_name)


def upload_log_to_azure(file_path, connection_string, container_name, blob_name=None):
    """
    Uploads a file to Azure Blob Storage.
    Requires azure-storage-blob and Azure credentials configured.
    """
    from azure.storage.blob import BlobServiceClient
    blob_service_client = BlobServiceClient.from_connection_string(connection_string)
    blob_client = blob_service_client.get_blob_client(container=container_name, blob=blob_name or os.path.basename(file_path))
    with open(file_path, "rb") as data:
        blob_client.upload_blob(data, overwrite=True)


def send_log_via_email(file_path):
    """
    Sends the log file as an email attachment using env vars for config.
    """
    import smtplib
    from email.message import EmailMessage
    to_email = os.getenv("LOG_EMAIL_TO")
    subject = os.getenv("LOG_EMAIL_SUBJECT", "Transcript Log")
    smtp_config = {
        "host": os.getenv("SMTP_HOST"),
        "port": int(os.getenv("SMTP_PORT", 465)),
        "username": os.getenv("SMTP_USERNAME"),
        "password": os.getenv("SMTP_PASSWORD"),
        "from_email": os.getenv("SMTP_FROM"),
    }
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = smtp_config["from_email"]
    msg["To"] = to_email
    msg.set_content("See attached transcript log.")
    with open(file_path, "rb") as f:
        msg.add_attachment(f.read(), maintype="text", subtype="plain", filename=os.path.basename(file_path))
    with smtplib.SMTP_SSL(smtp_config["host"], smtp_config["port"]) as server:
        server.login(smtp_config["username"], smtp_config["password"])
        server.send_message(msg)


def handle_log_uploads(file_path):
    """
    Handles log uploads to cloud/email based on env vars.
    Skips upload if validation fails.
    """
    # Email
    if os.getenv("LOG_EMAIL_ENABLED", "false").lower() == "true":
        if validate_email_env():
            send_log_via_email(file_path)
        else:
            print("Email log upload skipped due to missing config.")
    # Cloud
    provider = os.getenv("LOG_CLOUD_PROVIDER", "none").lower()
    if provider == "s3":
        if validate_cloud_env():
            upload_log_to_s3(file_path, os.getenv("LOG_S3_BUCKET"))
        else:
            print("S3 log upload skipped due to missing config.")
    elif provider == "azure":
        if validate_cloud_env():
            upload_log_to_azure(file_path, os.getenv("AZURE_STORAGE_CONNECTION_STRING"), os.getenv("LOG_AZURE_CONTAINER"))
        else:
            print("Azure log upload skipped due to missing config.")
