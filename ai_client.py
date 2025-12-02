import os
import json
from azure.ai.inference import ChatCompletionsClient
from azure.ai.inference.models import SystemMessage, UserMessage
from azure.core.credentials import AzureKeyCredential

# Using GitHub Models endpoint
ENDPOINT = "https://models.github.ai/inference"
MODEL_NAME = "gpt-4o" # Using gpt-4o as a powerful default

def generate_questions(text, num_questions=5):
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        print("Warning: GITHUB_TOKEN not found.")
        return mock_questions(num_questions)

    try:
        client = ChatCompletionsClient(
            endpoint=ENDPOINT,
            credential=AzureKeyCredential(token),
        )

        prompt = (
            f"Create {num_questions} multiple-choice questions based on the following text. "
            "Provide the output strictly as a JSON array of objects. "
            "Each object must have: 'question' (string), 'options' (array of 4 strings), and 'correct_index' (integer 0-3). "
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
            max_tokens=2000
        )

        content = response.choices[0].message.content
        
        # Clean up potential markdown code blocks
        content = content.replace("```json", "").replace("```", "").strip()
        
        questions = json.loads(content)
        return questions
    except Exception as e:
        print(f"Error calling AI API: {e}")
        return mock_questions(num_questions)

def mock_questions(num):
    # Fallback if API fails
    return [
        {
            "question": f"This is a mock question #{i+1} (AI API Token missing or failed). What is 2+2?",
            "options": ["3", "4", "5", "6"],
            "correct_index": 1
        }
        for i in range(num)
    ]
