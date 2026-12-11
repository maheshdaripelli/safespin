# S3 + EC2 demo deployment

This is an HTTP-only prototype, not production authentication. Use fictional data only. Restrict EC2 inbound TCP 8000 to approved demo viewers' public IPs; SSH to administrator IP only. CORS is not authorization. Never publish Groq keys or SQLite files. Do not enable real vendor integrations on this demo.

## EC2 (Ubuntu, user ubuntu)
Clone the full repository (backend reads frontend/data.json).
```sh
git clone -b feat/v9-support https://github.com/maheshdaripelli/safespin.git ~/safespin
cd ~/safespin/backend
sudo apt update
sudo apt install -y python3-venv
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
mkdir -p ~/safespin-data
touch .env
chmod 600 .env
```
Edit .env with:
```env
GROQ_API_KEY=replace_me
GROQ_MODEL=openai/gpt-oss-20b
CORS_ORIGINS=http://YOUR_BUCKET.s3-website-YOUR_REGION.amazonaws.com
SQLITE_PATH=/home/ubuntu/safespin-data/accounts.sqlite3
```
Use the exact S3 website origin displayed in AWS. Keep the data directory on persistent EBS; back it up. If migrating existing data, stop the old backend before copying its database.
```sh
sudo cp ../deploy/safespin.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now safespin
curl http://127.0.0.1:8000/health
sudo journalctl -u safespin -n 50 --no-pager
```
## S3 frontend
On your development machine, use the EC2 public IP (prefer a stable Elastic IP).
```sh
cd frontend
npm install
VITE_API_URL=http://YOUR_EC2_IP:8000 npm run build
```
Create an S3 bucket, enable static website hosting with index.html as index document. Permit public read of frontend objects only, subject to account policy. Upload only dist contents, not repository or .env files. Example bucket policy (replace YOUR_BUCKET):
```json
{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":"*","Action":"s3:GetObject","Resource":"arn:aws:s3:::YOUR_BUCKET/*"}]}
```
```sh
aws s3 sync dist/ s3://YOUR_BUCKET/
```
Open the S3 website endpoint, test both demo accounts, refresh routes, test dashboard, chat and PDF export. Hash routes avoid S3 path errors. Customer section anchors remain on the same document. Do not use real credentials over HTTP.

## Updates
Pull the branch on EC2, install requirements if changed, restart safespin. Rebuild frontend with the same API URL and sync dist again. No separate database service required. Public deployment is not approved for real customer data: backend role enforcement, HTTPS, rate limiting and secure sessions remain necessary.
