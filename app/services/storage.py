"""
Cloud Storage Service
=====================
Unified interface for local, Wasabi (S3), Google Drive, and OneDrive storage.
Each client gets their own private folder.
"""

import os
import uuid
import logging
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


class StorageService:
    """Factory that returns the configured storage backend."""

    @staticmethod
    def get_backend(app_config=None):
        if app_config is None:
            from flask import current_app
            app_config = current_app.config

        provider = app_config.get("CLOUD_STORAGE_PROVIDER", "local")
        if provider == "wasabi":
            return WasabiStorage(app_config)
        elif provider == "gdrive":
            return GoogleDriveStorage(app_config)
        elif provider == "onedrive":
            return OneDriveStorage(app_config)
        else:
            return LocalStorage(app_config)


class LocalStorage:
    """Store files on local filesystem (default, good for dev)."""

    def __init__(self, config):
        self.base_path = config.get("UPLOAD_FOLDER", "/app/uploads")

    def upload(self, file_obj, user_id, filename, subfolder="files"):
        safe_name = f"{uuid.uuid4().hex}_{filename}"
        user_dir = os.path.join(self.base_path, str(user_id), subfolder)
        os.makedirs(user_dir, exist_ok=True)
        full_path = os.path.join(user_dir, safe_name)
        file_obj.save(full_path)
        logger.info("LOCAL UPLOAD | user=%s | file=%s | path=%s", user_id, filename, full_path)
        return {"provider": "local", "path": full_path, "cloud_id": None}

    def download(self, path):
        if os.path.exists(path):
            return open(path, "rb")
        return None

    def delete(self, path):
        if os.path.exists(path):
            os.remove(path)
            return True
        return False

    def list_files(self, user_id, subfolder="files"):
        user_dir = os.path.join(self.base_path, str(user_id), subfolder)
        if not os.path.exists(user_dir):
            return []
        return os.listdir(user_dir)


class WasabiStorage:
    """Wasabi / S3-compatible cloud storage."""

    def __init__(self, config):
        import boto3
        self.bucket = config.get("WASABI_BUCKET", "readypackets")
        self.client = boto3.client(
            "s3",
            endpoint_url=f"https://s3.{config.get('WASABI_REGION', 'us-east-1')}.wasabisys.com",
            aws_access_key_id=config.get("WASABI_ACCESS_KEY"),
            aws_secret_access_key=config.get("WASABI_SECRET_KEY"),
            region_name=config.get("WASABI_REGION", "us-east-1"),
        )

    def upload(self, file_obj, user_id, filename, subfolder="files"):
        safe_name = f"{uuid.uuid4().hex}_{filename}"
        key = f"clients/{user_id}/{subfolder}/{safe_name}"
        self.client.upload_fileobj(file_obj, self.bucket, key)
        logger.info("WASABI UPLOAD | user=%s | key=%s", user_id, key)
        return {"provider": "wasabi", "path": key, "cloud_id": key}

    def download(self, path):
        import io
        buf = io.BytesIO()
        self.client.download_fileobj(self.bucket, path, buf)
        buf.seek(0)
        return buf

    def delete(self, path):
        self.client.delete_object(Bucket=self.bucket, Key=path)
        return True

    def list_files(self, user_id, subfolder="files"):
        prefix = f"clients/{user_id}/{subfolder}/"
        resp = self.client.list_objects_v2(Bucket=self.bucket, Prefix=prefix)
        return [obj["Key"] for obj in resp.get("Contents", [])]


class GoogleDriveStorage:
    """Google Drive storage backend."""

    def __init__(self, config):
        self.creds_path = config.get("GOOGLE_DRIVE_CREDENTIALS")
        self._service = None

    @property
    def service(self):
        if self._service is None:
            from google.oauth2 import service_account
            from googleapiclient.discovery import build
            creds = service_account.Credentials.from_service_account_file(
                self.creds_path, scopes=["https://www.googleapis.com/auth/drive"]
            )
            self._service = build("drive", "v3", credentials=creds)
        return self._service

    def _get_or_create_folder(self, name, parent_id=None):
        query = f"name='{name}' and mimeType='application/vnd.google-apps.folder' and trashed=false"
        if parent_id:
            query += f" and '{parent_id}' in parents"
        results = self.service.files().list(q=query, spaces="drive").execute()
        items = results.get("files", [])
        if items:
            return items[0]["id"]
        meta = {"name": name, "mimeType": "application/vnd.google-apps.folder"}
        if parent_id:
            meta["parents"] = [parent_id]
        folder = self.service.files().create(body=meta, fields="id").execute()
        return folder["id"]

    def upload(self, file_obj, user_id, filename, subfolder="files"):
        from googleapiclient.http import MediaIoBaseUpload
        folder_id = self._get_or_create_folder(str(user_id))
        sub_id = self._get_or_create_folder(subfolder, folder_id)
        media = MediaIoBaseUpload(file_obj, mimetype="application/octet-stream")
        meta = {"name": filename, "parents": [sub_id]}
        gfile = self.service.files().create(body=meta, media_body=media, fields="id").execute()
        file_id = gfile["id"]
        logger.info("GDRIVE UPLOAD | user=%s | file_id=%s", user_id, file_id)
        return {"provider": "gdrive", "path": file_id, "cloud_id": file_id}

    def download(self, path):
        import io
        from googleapiclient.http import MediaIoBaseDownload
        request = self.service.files().get_media(fileId=path)
        buf = io.BytesIO()
        downloader = MediaIoBaseDownload(buf, request)
        done = False
        while not done:
            _, done = downloader.next_chunk()
        buf.seek(0)
        return buf

    def delete(self, path):
        self.service.files().delete(fileId=path).execute()
        return True


class OneDriveStorage:
    """OneDrive storage backend using MSAL."""

    def __init__(self, config):
        self.client_id = config.get("ONEDRIVE_CLIENT_ID")
        self.client_secret = config.get("ONEDRIVE_CLIENT_SECRET")
        self._token = None

    def _get_token(self):
        import msal
        app = msal.ConfidentialClientApplication(
            self.client_id, authority="https://login.microsoftonline.com/common",
            client_credential=self.client_secret,
        )
        result = app.acquire_token_for_client(scopes=["https://graph.microsoft.com/.default"])
        return result.get("access_token")

    def upload(self, file_obj, user_id, filename, subfolder="files"):
        import requests
        token = self._get_token()
        path = f"/me/drive/root:/ReadyPackets/{user_id}/{subfolder}/{filename}:/content"
        resp = requests.put(
            f"https://graph.microsoft.com/v1.0{path}",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/octet-stream"},
            data=file_obj.read(),
        )
        data = resp.json()
        file_id = data.get("id", "")
        logger.info("ONEDRIVE UPLOAD | user=%s | file_id=%s", user_id, file_id)
        return {"provider": "onedrive", "path": file_id, "cloud_id": file_id}

    def download(self, path):
        import requests, io
        token = self._get_token()
        resp = requests.get(
            f"https://graph.microsoft.com/v1.0/me/drive/items/{path}/content",
            headers={"Authorization": f"Bearer {token}"},
        )
        return io.BytesIO(resp.content)

    def delete(self, path):
        import requests
        token = self._get_token()
        requests.delete(
            f"https://graph.microsoft.com/v1.0/me/drive/items/{path}",
            headers={"Authorization": f"Bearer {token}"},
        )
        return True
