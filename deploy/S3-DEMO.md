# Standalone S3 demo

From frontend run `npm install` then `npm run build`. Production defaults to demo mode. Upload only dist contents to S3 static website hosting, with index.html as index document. No EC2 or Groq key required. Use fictional data only. Authentication and AI are simulated. Requests are browser-local. External images may require internet access.

Local demo: `VITE_APP_MODE=demo npm run dev`.

Live build: `VITE_APP_MODE=live VITE_API_URL=http://YOUR_BACKEND:8000 npm run build`.

Before presenting, test both logins, dashboard, PDF, request submission and both assistants with backend stopped.
