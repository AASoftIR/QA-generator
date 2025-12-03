import os
import json
import re
from azure.ai.inference import ChatCompletionsClient
from azure.ai.inference.models import SystemMessage, UserMessage
from azure.core.credentials import AzureKeyCredential

# Using GitHub Models endpoint
ENDPOINT = "https://models.github.ai/inference"
MODEL_NAME = "gpt-4o" # Using gpt-4o as a powerful default

def generate_questions(text, num_questions=5, language='english', difficulty='medium'):
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        print("Warning: GITHUB_TOKEN not found.")
        return mock_questions(num_questions, language)

    try:
        client = ChatCompletionsClient(
            endpoint=ENDPOINT,
            credential=AzureKeyCredential(token),
        )

        lang_instruction = f"Generate the questions and options in {language} language."
        
        difficulty_prompt = ""
        if difficulty == 'easy':
            difficulty_prompt = "The questions should be simple and straightforward, suitable for beginners."
        elif difficulty == 'hard':
            difficulty_prompt = "The questions should be complex, requiring deep understanding and analysis."
        else:
            difficulty_prompt = "The questions should be of moderate difficulty."

        prompt = (
            f"Create {num_questions} multiple-choice questions based on the following text. "
            f"{lang_instruction} {difficulty_prompt} "
            "Also generate a short, English name for this exam in the format 'exam-NAME' (e.g., 'exam-Physics-Basics'). "
            "Provide the output strictly as a JSON object with two keys: "
            "'name' (string) and 'questions' (array of objects). "
            "Each question object must have: 'question' (string), 'options' (array of 4 strings), and 'correct_index' (integer 0-3). "
            "Do not include any markdown formatting like ```json. Just the raw JSON string. "
            f"Text: {text[:4000]}"
        )

        response = client.complete(
            messages=[
                SystemMessage("You are a helpful assistant that generates exam questions in JSON format."),
                UserMessage(prompt),
            ],
            model=MODEL_NAME,
            temperature=0.7,
            max_tokens=4000
        )

        content = response.choices[0].message.content
        
        # Clean up potential markdown code blocks
        content = content.replace("```json", "").replace("```", "").strip()
        
        try:
            data = json.loads(content)
            # Handle both new format and potential fallback/old format
            if isinstance(data, list):
                return {"name": "exam-Generated", "questions": data}
            return data
        except json.JSONDecodeError:
            # Try to find JSON object in the text using regex
            match = re.search(r'\{.*\}', content, re.DOTALL)
            if match:
                data = json.loads(match.group(0))
                if isinstance(data, list):
                     return {"name": "exam-Generated", "questions": data}
                return data
            else:
                # Fallback for array only
                match_arr = re.search(r'\[.*\]', content, re.DOTALL)
                if match_arr:
                    return {"name": "exam-Generated", "questions": json.loads(match_arr.group(0))}
                raise

        return data
    except Exception as e:
        print(f"Error calling AI API: {e}")
        return {"name": "exam-Mock", "questions": mock_questions(num_questions, language)}

def mock_questions(num, language='english'):
    # Fallback if API fails
    if language == 'persian':
        return [
            {
                "question": f"این یک سوال آزمایشی شماره {i+1} است (توکن هوش مصنوعی یافت نشد). حاصل ۲+۲ چیست؟",
                "options": ["۳", "۴", "۵", "۶"],
                "correct_index": 1
            }
            for i in range(num)
        ]
    
    return [
        {
            "question": f"This is a mock question #{i+1} (AI API Token missing or failed). What is 2+2?",
            "options": ["3", "4", "5", "6"],
            "correct_index": 1
        }
        for i in range(num)
    ]
