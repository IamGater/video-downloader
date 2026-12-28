# YouTube Full HD Downloader

A small Windows app for downloading multiple videos. Paste one YouTube URL per line, choose a folder, and click **Download all videos**. Downloads run one after another at the best available quality up to 1080p, with audio and video combined.

## Run

1. Install Python 3.10 or newer.
2. Install FFmpeg and add it to `PATH` (needed when YouTube provides separate video and audio streams).
3. Double-click `Launch.bat`, or run:

   ```powershell
   python -m pip install -r requirements.txt
   python app.py
   ```

Download only videos you are authorized to save, and follow applicable rules and service terms.
