# AI Exam Generator

## [Project Link](https://ai.aasoft-com.serv00.net)

A powerful, modern Flask application that uses AI to generate multiple-choice exams from uploaded PDFs or text input. Features a stunning "Vercel-like" dark UI with Matrix-style animations, 3D effects, and sound interactions.

## Features

- **AI-Powered Generation**: Uses GitHub Models (GPT-4o) to create relevant questions.
- **PDF & Text Support**: Upload study materials or paste text directly.
- **Modern UI/UX**:
  - Dark mode with "Matrix" rain background.
  - Glassmorphism cards and 3D animations.
  - Sound effects for interactions.
- **Email Notifications**: Get a direct link to your exam via email when it's ready.
- **Async Processing**: Background generation so you don't have to wait.
- **Auto-Grading**: Instant results with detailed feedback.
- **Temporary Exams**: Exams automatically expire and are deleted after 24 hours.

## New Features (v2.0)

- **Admin Panel**: Manage exams and admins.
  - URL: `/admin/login`
  - Default Credentials: `admin` / `admin123`
- **Multi-language Support**: Generate exams in English or Persian (Farsi).
  - Persian support includes RTL layout and Vazirmatn font.
- **Export Options**: Export exams to PDF (via Print) or Markdown.
- **Enhanced UI**: Improved toolbar and share functionality.

## Setup

1.  **Clone the repository**

    ```bash
    git clone https://github.com/AASoftIR/QA-generator
    cd QA
    ```

2.  **Create a virtual environment**

    ```bash
    python -m venv venv
    # Windows
    .\venv\Scripts\activate
    # Mac/Linux
    source venv/bin/activate
    ```

3.  **Install dependencies**

    ```bash
    pip install -r requirements.txt
    ```

4.  **Configure Environment Variables**

    - Add your GitHub Token (for AI models).
    - Add your SMTP details (for email notifications).

    ```env
    GITHUB_TOKEN=your_github_token
    MAIL_SERVER=smtp.gmail.com
    MAIL_PORT=587
    MAIL_USERNAME=your_email@gmail.com
    MAIL_PASSWORD=your_app_password
    ```

5.  **Run the Application**

    ```bash
    python app.py
    ```

6.  **Open in Browser**
    Visit `http://127.0.0.1:5000`

## Tech Stack

- **Backend**: Flask, SQLAlchemy, Azure AI Inference
- **Frontend**: HTML5, CSS3, JavaScript (Canvas API, Web Audio API)
- **Database**: SQLite

## License

MIT
