# MyVoice Studio – Vercel Production Deployment Guide

## 1. Architectural Overview

MyVoice Studio is architected with a **production-grade hybrid deployment**:

| Component | Hosting Environment | Responsibilities | Runtime / Technology |
| :--- | :--- | :--- | :--- |
| **Vercel Web Dashboard** | Vercel Edge (`public/index.html`) | Instant global CDN delivery, responsive UI, slide viewer, script editor | Static HTML5 / CSS3 / Vanilla JS |
| **Vercel Serverless API** | Vercel Serverless (`api/index.py`) | Presentation JSON generation, slide narration, AI script editing | Python 3.11 (`@vercel/python`), Google GenAI SDK |
| **Local Studio (Desktop)** | Local Workstation (`main.py`) | 10-Tab Gradio Dashboard, FFmpeg MP4 rendering, local Edge-TTS voice cloning | Python 3.11, Gradio 6, FFmpeg, SQLite WAL |

---

## 2. Prerequisites for Vercel

1. A free or pro [Vercel account](https://vercel.com).
2. Your Google Gemini API key from [Google AI Studio](https://aistudio.google.com).
3. Your GitHub repository: `https://github.com/asharina10/myvoice-studio`.

---

## 3. Required Environment Variables on Vercel

Add the following environment variables in your Vercel Project Settings (`Settings -> Environment Variables`):

| Variable Name | Recommended Value | Description |
| :--- | :--- | :--- |
| `GEMINI_API_KEY` | `your_actual_gemini_api_key` | Authenticates Gemini 3.x requests. Keep strictly private. |
| `GEMINI_MODEL` | `gemini-3.8-flash` | Preferred default model. Supports fallback to `gemini-3.7-flash` / `3.5-flash`. |
| `VERCEL` | `1` | (Automatically provided by Vercel) triggers `/tmp` storage paths. |

> [!IMPORTANT]
> Never commit your real API key to GitHub. Always set `GEMINI_API_KEY` in the Vercel dashboard environment variables.

---

## 4. Option A: Deploy via GitHub (Recommended)

1. Open [Vercel Dashboard](https://vercel.com/new).
2. Under **Import Git Repository**, select `asharina10/myvoice-studio`.
3. In the project configuration screen:
   * **Framework Preset:** `Other` (or leave as auto-detected).
   * **Root Directory:** `./`
4. Expand **Environment Variables**:
   * Key: `GEMINI_API_KEY` | Value: `your_gemini_api_key`
   * Key: `GEMINI_MODEL` | Value: `gemini-3.8-flash`
5. Click **Deploy**.
6. Vercel will build the Python Serverless Function and static assets in under 60 seconds.

---

## 5. Option B: Deploy via Vercel CLI

If you have Node.js and the Vercel CLI installed:

```bash
# 1. Install Vercel CLI (if not installed)
npm install -g vercel

# 2. Login to Vercel
vercel login

# 3. Deploy preview
vercel

# 4. Set Environment Variables
vercel env add GEMINI_API_KEY production
vercel env add GEMINI_MODEL production

# 5. Deploy Production
vercel --prod
```

---

## 6. Post-Deployment Verification Endpoints

Once deployed, verify your live deployment using these endpoints:

1. **Web Dashboard:**
   `https://<your-project>.vercel.app/`
2. **API Health Check:**
   `https://<your-project>.vercel.app/api/health`
   *Expected response:*
   ```json
   {
     "status": "healthy",
     "service": "MyVoice Studio Vercel API",
     "active_model": "gemini-3.8-flash",
     "quota_cooldown_active": false,
     "version": "1.0.0"
   }
   ```
3. **Discovered Models Check:**
   `https://<your-project>.vercel.app/api/models`
4. **Voice Cloning Benchmark Matrix:**
   `https://<your-project>.vercel.app/api/voice-models`
