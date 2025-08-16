from flask import Blueprint, request, jsonify
from flask_cors import cross_origin
import json
import os
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
import openai

forms_bp = Blueprint('forms', __name__)

# If modifying these scopes, delete the file token.json.
SCOPES = ['https://www.googleapis.com/auth/forms.body', 'https://www.googleapis.com/auth/drive']

def get_google_service():
    """Shows basic usage of the Forms API."""
    creds = None
    # The file token.json stores the user's access and refresh tokens. It is
    # created automatically when the authorization flow completes for the first
    # time.
    token_path = os.path.join(os.path.dirname(__file__), '..', 'token.json')
    if os.path.exists(token_path):
        creds = Credentials.from_authorized_user_file(token_path, SCOPES)
    # If there are no (valid) credentials available, let the user log in.
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            # For now, return None if no credentials
            return None
    
    try:
        service = build('forms', 'v1', credentials=creds)
        return service
    except HttpError as error:
        print(f'An error occurred: {error}')
        return None

@forms_bp.route('/generate-json', methods=['POST'])
@cross_origin()
def generate_json():
    """Generate Google Forms JSON from user input"""
    try:
        data = request.get_json()
        form_title = data.get('formTitle', '')
        form_description = data.get('formDescription', '')
        requirements = data.get('requirements', '')
        
        # Parse requirements into questions
        questions = []
        for req in requirements.strip().split('\n'):
            req = req.strip()
            if not req:
                continue

            question_data = {
                "title": req,
                "required": False
            }

            # Determine question type based on Arabic keywords
            req_lower = req.lower()
            if "مطلوب" in req_lower or "(مطلوب)" in req_lower:
                question_data["required"] = True
            
            if "إجابة قصيرة" in req_lower or "اسم" in req_lower or "بريد" in req_lower:
                question_data["type"] = "text"
            elif "إجابة طويلة" in req_lower or "تعليقات" in req_lower or "وصف" in req_lower:
                question_data["type"] = "paragraph"
            elif "تقييم" in req_lower or "مقياس" in req_lower:
                question_data["type"] = "scale"
            elif "تاريخ" in req_lower:
                question_data["type"] = "date"
            elif "وقت" in req_lower:
                question_data["type"] = "time"
            elif "اختيار متعدد" in req_lower or "خيارات" in req_lower:
                question_data["type"] = "multiple_choice"
                question_data["options"] = []
            elif "مربع اختيار" in req_lower or "تحديد متعدد" in req_lower:
                question_data["type"] = "checkbox"
                question_data["options"] = []
            else:
                question_data["type"] = "text"
            
            questions.append(question_data)
        
        form_json = {
            "title": form_title,
            "description": form_description,
            "questions": questions
        }
        
        return jsonify({
            "success": True,
            "json": form_json
        })
        
    except Exception as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

@forms_bp.route('/create-form', methods=['POST'])
@cross_origin()
def create_form():
    """Create actual Google Form using Forms API"""
    try:
        service = get_google_service()
        if not service:
            return jsonify({
                "success": False,
                "error": "Google authentication required. Please set up credentials."
            }), 401
        
        data = request.get_json()
        form_title = data.get('formTitle', '')
        form_description = data.get('formDescription', '')
        questions = data.get('questions', [])
        
        # Create the form
        form = {
            "info": {
                "title": form_title,
                "description": form_description
            }
        }
        
        # Create form
        result = service.forms().create(body=form).execute()
        form_id = result['formId']
        
        # Add questions to the form
        requests_body = []
        for i, question in enumerate(questions):
            question_item = {
                "createItem": {
                    "item": {
                        "title": question['title'],
                        "questionItem": {}
                    },
                    "location": {
                        "index": i
                    }
                }
            }
            
            # Set question type
            if question['type'] == 'text':
                question_item["createItem"]["item"]["questionItem"]["question"] = {
                    "required": question.get('required', False),
                    "textQuestion": {
                        "paragraph": False
                    }
                }
            elif question['type'] == 'paragraph':
                question_item["createItem"]["item"]["questionItem"]["question"] = {
                    "required": question.get('required', False),
                    "textQuestion": {
                        "paragraph": True
                    }
                }
            elif question['type'] == 'multiple_choice':
                question_item["createItem"]["item"]["questionItem"]["question"] = {
                    "required": question.get('required', False),
                    "choiceQuestion": {
                        "type": "RADIO",
                        "options": [{"value": opt} for opt in question.get('options', ['خيار 1', 'خيار 2', 'خيار 3'])]
                    }
                }
            elif question['type'] == 'checkbox':
                question_item["createItem"]["item"]["questionItem"]["question"] = {
                    "required": question.get('required', False),
                    "choiceQuestion": {
                        "type": "CHECKBOX",
                        "options": [{"value": opt} for opt in question.get('options', ['خيار 1', 'خيار 2', 'خيار 3'])]
                    }
                }
            elif question['type'] == 'scale':
                question_item["createItem"]["item"]["questionItem"]["question"] = {
                    "required": question.get('required', False),
                    "scaleQuestion": {
                        "low": 1,
                        "high": 5,
                        "lowLabel": "ضعيف",
                        "highLabel": "ممتاز"
                    }
                }
            elif question['type'] == 'date':
                question_item["createItem"]["item"]["questionItem"]["question"] = {
                    "required": question.get('required', False),
                    "dateQuestion": {
                        "includeTime": False
                    }
                }
            elif question['type'] == 'time':
                question_item["createItem"]["item"]["questionItem"]["question"] = {
                    "required": question.get('required', False),
                    "timeQuestion": {
                        "duration": False
                    }
                }
            
            requests_body.append(question_item)
        
        # Batch update the form
        if requests_body:
            service.forms().batchUpdate(
                formId=form_id,
                body={"requests": requests_body}
            ).execute()
        
        form_url = f"https://docs.google.com/forms/d/{form_id}/edit"
        
        return jsonify({
            "success": True,
            "form_id": form_id,
            "form_url": form_url,
            "message": "تم إنشاء النموذج بنجاح!"
        })
        
    except Exception as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

@forms_bp.route('/enhance-with-ai', methods=['POST'])
@cross_origin()
def enhance_with_ai():
    """Use ChatGPT to enhance form questions"""
    try:
        data = request.get_json()
        form_title = data.get('formTitle', '')
        form_description = data.get('formDescription', '')
        topic = data.get('topic', '')
        
        # Use OpenAI to generate enhanced questions
        client = openai.OpenAI()
        
        prompt = f"""
        أنشئ أسئلة نموذج جوجل باللغة العربية للموضوع التالي:
        العنوان: {form_title}
        الوصف: {form_description}
        الموضوع: {topic}
        
        يرجى إنشاء 7-10 أسئلة متنوعة تشمل:
        - أسئلة نصية قصيرة
        - أسئلة نصية طويلة
        - أسئلة اختيار متعدد
        - أسئلة مقياس تقييم
        - أسئلة تاريخ ووقت حسب الحاجة
        
        اكتب كل سؤال في سطر منفصل واستخدم الكلمات المفتاحية التالية:
        - "(مطلوب)" للأسئلة الإجبارية
        - "(مقياس من 1-5)" للتقييمات
        - "(اختيار متعدد: خيار1، خيار2، خيار3)" للخيارات المتعددة
        - "(إجابة طويلة)" للنصوص الطويلة
        """
        
        response = client.chat.completions.create(
            model="gpt-4.1-mini",
            messages=[
                {"role": "system", "content": "أنت مساعد ذكي متخصص في إنشاء نماذج جوجل باللغة العربية."},
                {"role": "user", "content": prompt}
            ],
            max_tokens=1000,
            temperature=0.7
        )
        
        enhanced_questions = response.choices[0].message.content.strip()
        
        return jsonify({
            "success": True,
            "enhanced_questions": enhanced_questions
        })
        
    except Exception as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

@forms_bp.route('/auth-status', methods=['GET'])
@cross_origin()
def auth_status():
    """Check Google authentication status"""
    token_path = os.path.join(os.path.dirname(__file__), '..', 'token.json')
    if os.path.exists(token_path):
        return jsonify({"authenticated": True})
    else:
        return jsonify({"authenticated": False})

