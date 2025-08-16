from flask import Blueprint, request, jsonify
from flask_cors import cross_origin
import os
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
import io
from googleapiclient.http import MediaIoBaseUpload

drive_bp = Blueprint('drive', __name__)

SCOPES = ['https://www.googleapis.com/auth/drive.file']

def get_drive_service():
    """Get Google Drive service"""
    creds = None
    token_path = os.path.join(os.path.dirname(__file__), '..', 'token.json')
    if os.path.exists(token_path):
        creds = Credentials.from_authorized_user_file(token_path, SCOPES)
    
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            return None
    
    try:
        service = build('drive', 'v3', credentials=creds)
        return service
    except HttpError as error:
        print(f'An error occurred: {error}')
        return None

@drive_bp.route('/save-to-drive', methods=['POST'])
@cross_origin()
def save_to_drive():
    """Save form JSON to Google Drive"""
    try:
        service = get_drive_service()
        if not service:
            return jsonify({
                "success": False,
                "error": "Google Drive authentication required."
            }), 401
        
        data = request.get_json()
        form_json = data.get('formJson', {})
        filename = data.get('filename', 'google_form.json')
        
        # Create file content
        file_content = str(form_json).encode('utf-8')
        media = MediaIoBaseUpload(
            io.BytesIO(file_content),
            mimetype='application/json',
            resumable=True
        )
        
        # File metadata
        file_metadata = {
            'name': filename,
            'parents': []  # Save to root directory
        }
        
        # Upload file
        file = service.files().create(
            body=file_metadata,
            media_body=media,
            fields='id,name,webViewLink'
        ).execute()
        
        return jsonify({
            "success": True,
            "file_id": file.get('id'),
            "file_name": file.get('name'),
            "file_url": file.get('webViewLink'),
            "message": "تم حفظ الملف في جوجل درايف بنجاح!"
        })
        
    except Exception as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

@drive_bp.route('/create-folder', methods=['POST'])
@cross_origin()
def create_folder():
    """Create a folder in Google Drive"""
    try:
        service = get_drive_service()
        if not service:
            return jsonify({
                "success": False,
                "error": "Google Drive authentication required."
            }), 401
        
        data = request.get_json()
        folder_name = data.get('folderName', 'Google Forms')
        
        # Folder metadata
        folder_metadata = {
            'name': folder_name,
            'mimeType': 'application/vnd.google-apps.folder'
        }
        
        # Create folder
        folder = service.files().create(
            body=folder_metadata,
            fields='id,name,webViewLink'
        ).execute()
        
        return jsonify({
            "success": True,
            "folder_id": folder.get('id'),
            "folder_name": folder.get('name'),
            "folder_url": folder.get('webViewLink'),
            "message": "تم إنشاء المجلد بنجاح!"
        })
        
    except Exception as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

@drive_bp.route('/list-files', methods=['GET'])
@cross_origin()
def list_files():
    """List files in Google Drive"""
    try:
        service = get_drive_service()
        if not service:
            return jsonify({
                "success": False,
                "error": "Google Drive authentication required."
            }), 401
        
        # List files
        results = service.files().list(
            pageSize=10,
            fields="nextPageToken, files(id, name, mimeType, webViewLink, createdTime)"
        ).execute()
        
        items = results.get('files', [])
        
        return jsonify({
            "success": True,
            "files": items
        })
        
    except Exception as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

