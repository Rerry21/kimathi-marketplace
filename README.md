# Kimathi Marketplace

A full-stack marketplace web application where users can create listings, browse items, communicate with sellers, and manage their accounts.

## Tech Stack

- React + Vite
- Python + FastAPI (Uvicorn)
- PostgreSQL
- JWT Authentication
- Cloudinary
- Resend

## Requirements

- Node.js 18+ (for the frontend)
- Python 3.10+ (for the backend)
- PostgreSQL
- Cloudinary account
- Resend account

## Installation

Clone the repository:

```bash
git clone https://github.com/Rerry21/kimathi-marketplace.git
cd kimathi-marketplace
```

Install frontend dependencies:

```bash
cd Frontend
npm install
```

Set up the backend in a virtual environment and install its dependencies:

```bash
cd ../Backend
python -m venv .venv
```

Activate the virtual environment:

```bash
# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1

# macOS / Linux
source .venv/bin/activate
```

Then install the packages:

```bash
pip install -r requirements.txt
```

## Environment Variables

Create a `.env` file inside `Backend` and configure the required database, authentication, Cloudinary, email, and CORS variables:

```text
DATABASE_URL=
JWT_SECRET=
PORT=5000
FRONTEND_URL=http://localhost:5173
ALLOWED_ORIGINS=
ALLOW_LAN_ORIGINS=
TRUST_PROXY=
EXPOSE_ERRORS=
LOG_RESET_LINKS=
RESEND_API_KEY=
CLOUDINARY_CLOUD_NAME=
CLOUDINARY_API_KEY=
CLOUDINARY_API_SECRET=
```

Never commit the `.env` file.

The backend runs on port `5000` by default.

## Running the Project

Start the backend (with the virtual environment activated):

```bash
cd Backend
python main.py
```

For development with auto-reload on file changes:

```bash
uvicorn main:app --reload --port 5000 --host 0.0.0.0 --no-server-header
```

Start the frontend in another terminal:

```bash
cd Frontend
npm run dev
```

The frontend will be available at the Vite development URL, usually:

```text
http://localhost:5173
```

## Features

- User registration and login
- User authentication with JWT
- Create and manage marketplace listings
- Browse listings
- Messaging between users
- Image uploads
- User profiles
- Reporting system
- Admin functionality
- Account management
- Email functionality

## Project Structure

```text
kimathi-marketplace/
├── Backend/
│   ├── main.py
│   ├── requirements.txt
│   ├── compat/
│   ├── config/
│   ├── dependencies/
│   ├── routers/
│   └── services/
├── Frontend/
│   └── src/
└── README.md
```

## Project Status

The main marketplace functionality is implemented and the frontend is connected to the backend.

The project is still under development and some features may require further testing and refinement.

## License

No license has been added yet.
