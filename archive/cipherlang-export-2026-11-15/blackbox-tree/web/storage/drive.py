"""Google Drive provider — drive.file scope, resumable, not public by default."""
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaIoBaseUpload
import pathlib

APP_FOLDER = "Blackbox_Results"

def create_drive_service(access_token: str):
    creds = Credentials(token=access_token, scopes=["https://www.googleapis.com/auth/drive.file"])
    return build("drive", "v3", credentials=creds)

def folder_id_for(service, folder_id: str = None) -> str:
    if folder_id:
        return folder_id
    # find or create app folder within drive.file scope
    q = "mimeType = 'application/vnd.google-apps.folder' and name = '%s' and trashed = false" % APP_FOLDER
    r = service.files().list(q=q, fields="files(id,name)", pageSize=1).execute()
    if r.get("files"):
        return r["files"][0]["id"]
    meta = {"name": APP_FOLDER, "mimeType": "application/vnd.google-apps.folder"}
    return service.files().create(body=meta, fields="id").execute()["id"]

def list_folders(service, folder_id: str = None) -> list:
    parent = folder_id_for(service, folder_id)
    q = f"'{parent}' in parents and mimeType = 'application/vnd.google-apps.folder' and trashed = false"
    r = service.files().list(q=q, fields="files(id,name,modifiedTime)", pageSize=50).execute()
    return [{"id": f["id"], "name": f["name"], "modified": f.get("modifiedTime")} for f in r.get("files", [])]

def create_folder(service, name: str, parent_id: str = None) -> dict:
    parent = folder_id_for(service, parent_id)
    meta = {"name": name, "mimeType": "application/vnd.google-apps.folder", "parents": [parent]}
    out = service.files().create(body=meta, fields="id,name").execute()
    return {"id": out["id"], "name": out["name"]}

def upload_zip(service, zip_path: pathlib.Path, folder_id: str = None, max_bytes: int = 100 * 1024 * 1024) -> dict:
    if zip_path.stat().st_size > max_bytes:
        return {"ok": False, "error": "too large for Drive upload"}
    parent = folder_id_for(service, folder_id)
    meta = {"name": zip_path.name, "parents": [parent]}
    media = MediaFileUpload(str(zip_path), mimetype="application/zip", resumable=True)
    req = service.files().create(body=meta, media_body=media, fields="id,name,size,md5Checksum")
    resp = None
    while resp is None:
        status, resp = req.next_chunk()
    # verification: fetch metadata
    file_id = resp["id"]
    verify = service.files().get(fileId=file_id, fields="id,name,size,md5Checksum").execute()
    return {"ok": True, "file_id": file_id, "name": verify.get("name"), "size": int(verify.get("size", "0")),
            "md5": verify.get("md5Checksum"), "link": f"https://drive.google.com/uc?id={file_id}"}

def drive_health(access_token: str) -> dict:
    try:
        svc = create_drive_service(access_token)
        svc.about().get(fields="user").execute()
        return {"provider": "drive", "status": "CONNECTED"}
    except Exception as e:
        return {"provider": "drive", "status": "ERROR", "error": str(e)[:200]}
