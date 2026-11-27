# Kimathi Marketplace

A full-stack marketplace web application where users can create listings, browse items, communicate with sellers, and manage their accounts.

## Tech Stack

- React + Vite
- Node.js + Express
- PostgreSQL
- JWT Authentication
- Cloudinary
- Resend

## Requirements

- Node.js 18+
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

Install backend dependencies:

```bash
cd ../Backend
npm install
```

## Environment Variables

Create a `.env` file inside `Backend` and configure the required database, authentication, Cloudinary, email, and CORS variables.

The backend runs on port `5000` by default.

## Running the Project

Start the backend:

```bash
cd Backend
npm run dev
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
│   └── src/
├── Frontend/
│   └── src/
└── README.md
```

## Project Status

The main marketplace functionality is implemented and the frontend is connected to the backend.

The project is still under development and some features may require further testing and refinement.

## License

No license has been added yet.
